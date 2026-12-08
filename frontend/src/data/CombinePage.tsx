import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import "./strings";
import type { CleanState, CombinePreview, Dataset, DatasetSummary, Project } from "./types";
import { apiMessage, fmtNumber } from "./util";

type Mode = "join" | "concat";
const HOWS = ["inner", "left", "right", "outer"] as const;

export default function CombinePage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const navigate = useNavigate();
  const [datasets, setDatasets] = useState<DatasetSummary[] | null>(null);
  const [columns, setColumns] = useState<Record<string, string[]>>({});
  const [mode, setMode] = useState<Mode>("join");
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [pairs, setPairs] = useState<{ l: string; r: string }[]>([{ l: "", r: "" }]);
  const [how, setHow] = useState<(typeof HOWS)[number]>("left");
  const [picked, setPicked] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [preview, setPreview] = useState<CombinePreview | null>(null);
  const [busy, setBusy] = useState<"" | "preview" | "create">("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<Project>(`/api/projects/${id}/`).then((p) => {
      const list = p.datasets ?? [];
      setDatasets(list);
      if (list.length >= 2) {
        setLeft(list[0].id);
        setRight(list[1].id);
      }
    });
  }, [id]);

  // Colonnes du tableau après nettoyage : c'est celui que la combinaison utilise.
  useEffect(() => {
    for (const d of datasets ?? []) {
      if (columns[d.id]) continue;
      api<CleanState>(`/api/datasets/${d.id}/clean/`)
        .then((s) => setColumns((c) => ({ ...c, [d.id]: s.profile.columns.map((x) => x.name) })))
        .catch(() => undefined);
    }
  }, [datasets, columns]);

  useEffect(() => setPreview(null), [mode, left, right, pairs, how, picked]);
  useEffect(() => {
    setPairs((ps) => ps.map((p) => ({ l: (columns[left] ?? []).includes(p.l) ? p.l : "", r: (columns[right] ?? []).includes(p.r) ? p.r : "" })));
  }, [left, right, columns]);

  function body() {
    if (mode === "concat") return { kind: "concat", datasets: picked };
    return { kind: "join", left, right, left_on: pairs.map((p) => p.l), right_on: pairs.map((p) => p.r), how };
  }
  const ready = mode === "concat" ? picked.length >= 2 : Boolean(left && right && left !== right && pairs.every((p) => p.l && p.r));

  async function run(kind: "preview" | "create") {
    setBusy(kind);
    setError("");
    try {
      if (kind === "preview") setPreview(await api<CombinePreview>(`/api/projects/${id}/combine/preview/`, { method: "POST", body: body() }));
      else {
        const d = await api<Dataset>(`/api/projects/${id}/combine/`, { method: "POST", body: { ...body(), name } });
        navigate(`/app/datasets/${d.id}`);
      }
    } catch (e) {
      setPreview(null);
      setError(apiMessage(t, e));
    } finally {
      setBusy("");
    }
  }

  if (!datasets) return <div className="page" aria-busy="true" />;
  if (datasets.length < 2)
    return (
      <div className="page">
        <Link className="crumb" to={`/app/projects/${id}`}>
          ← {t("data.combine.back")}
        </Link>
        <div className="glass empty">
          <p>{t("data.combine.needTwo")}</p>
        </div>
      </div>
    );

  const select = (value: string, set: (v: string) => void, label: string, options: { value: string; label: string }[]) => (
    <label>
      {label}
      <select value={value} onChange={(e) => set(e.target.value)}>
        <option value="" />
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
  const dsOptions = datasets.map((d) => ({ value: d.id, label: d.name }));
  const colOptions = (ds: string) => (columns[ds] ?? []).map((c) => ({ value: c, label: c }));

  return (
    <div className="page">
      <Link className="crumb" to={`/app/projects/${id}`}>
        ← {t("data.combine.back")}
      </Link>
      <header className="page-head">
        <h1>{t("data.combine.title")}</h1>
        <p>{t("data.combine.text")}</p>
      </header>

      <div className="mode-cards" role="radiogroup">
        {(["join", "concat"] as const).map((m) => (
          <button key={m} type="button" role="radio" aria-checked={mode === m} className={`glass mode ${mode === m ? "on" : ""}`} onClick={() => setMode(m)}>
            <strong>{t(m === "join" ? "data.combine.modeJoin" : "data.combine.modeConcat")}</strong>
            <span>{t(m === "join" ? "data.combine.modeJoinHelp" : "data.combine.modeConcatHelp")}</span>
          </button>
        ))}
      </div>

      {mode === "join" ? (
        <div className="glass combine-box">
          <div className="opts">
            {select(left, setLeft, t("data.combine.left"), dsOptions)}
            {select(right, setRight, t("data.combine.right"), dsOptions)}
          </div>
          <h3>{t("data.combine.keys")}</h3>
          {pairs.map((p, i) => (
            <div className="opts" key={i}>
              {select(p.l, (v) => setPairs(pairs.map((x, j) => (j === i ? { ...x, l: v } : x))), t("data.combine.leftKey"), colOptions(left))}
              <span className="eq" aria-hidden="true">
                =
              </span>
              {select(p.r, (v) => setPairs(pairs.map((x, j) => (j === i ? { ...x, r: v } : x))), t("data.combine.rightKey"), colOptions(right))}
              {pairs.length > 1 && (
                <button className="btn" type="button" onClick={() => setPairs(pairs.filter((_, j) => j !== i))}>
                  {t("data.combine.removeKey")}
                </button>
              )}
            </div>
          ))}
          {pairs.length < 3 && (
            <button className="btn" type="button" onClick={() => setPairs([...pairs, { l: "", r: "" }])}>
              + {t("data.combine.addKey")}
            </button>
          )}
          <h3>{t("data.combine.how")}</h3>
          <div className="how-cards" role="radiogroup">
            {HOWS.map((h) => (
              <button key={h} type="button" role="radio" aria-checked={how === h} className={`how ${how === h ? "on" : ""}`} onClick={() => setHow(h)}>
                <strong>{t(`data.combine.hows.${h}`, { returnObjects: true }) && (t(`data.combine.hows.${h}`, { returnObjects: true }) as string[])[0]}</strong>
                <span>{(t(`data.combine.hows.${h}`, { returnObjects: true }) as string[])[1]}</span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <fieldset className="glass combine-box picker">
          <legend>{t("data.combine.datasets")}</legend>
          {datasets.map((d) => (
            <label key={d.id} className={picked.includes(d.id) ? "on" : ""}>
              <input type="checkbox" checked={picked.includes(d.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, d.id] : picked.filter((x) => x !== d.id))} />
              {d.name}
            </label>
          ))}
        </fieldset>
      )}

      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}

      <div className="actions">
        <button className="btn" type="button" disabled={!ready || busy !== ""} onClick={() => void run("preview")}>
          {busy === "preview" ? t("data.combine.previewing") : t("data.combine.preview")}
        </button>
      </div>

      {preview && (
        <section className="glass combine-box" aria-live="polite">
          <h3>{t("data.combine.result")}</h3>
          <p className="effect-line">{t("data.combine.resultSize", { rows: fmtNumber(preview.n_rows, 0), cols: preview.n_cols })}</p>
          {mode === "join" ? (
            <ul className="report">
              <li>{t("data.combine.matched", { count: preview.report.both ?? 0 })}</li>
              <li>{t("data.combine.leftOnly", { count: preview.report.left_only ?? 0 })}</li>
              <li>{t("data.combine.rightOnly", { count: preview.report.right_only ?? 0 })}</li>
            </ul>
          ) : (
            (preview.report.columns_partial?.length ?? 0) > 0 && <p className="notice">{t("data.combine.partial", { columns: preview.report.columns_partial!.join(", ") })}</p>
          )}
          {mode === "join" && (preview.report.both ?? 0) === 0 && <p className="notice">{t("data.combine.warnNoMatch")}</p>}
          <div className="table-scroll" tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr>
                  {preview.columns.map((c) => (
                    <th key={c}>{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((r, i) => (
                  <tr key={i}>
                    {r.map((v, j) => (
                      <td key={j} className={v === null ? "nil" : typeof v === "number" ? "num" : ""}>
                        {v === null ? "∅" : String(v)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="opts">
            <label>
              {t("data.combine.name")}
              <input value={name} maxLength={120} placeholder={t("data.combine.namePlaceholder")} onChange={(e) => setName(e.target.value)} />
            </label>
            <button className="btn-primary" type="button" disabled={!name.trim() || busy !== ""} onClick={() => void run("create")}>
              {busy === "create" ? t("data.combine.creating") : t("data.combine.create")}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
