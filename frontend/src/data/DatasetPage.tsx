import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import ChartsPanel from "./ChartsPanel";
import ModelsPanel from "./ModelsPanel";
import CleanPanel from "./CleanPanel";
import ColumnCard from "./ColumnCard";
import "./strings";
import type { CleanState, Dataset, Preview } from "./types";
import { apiMessage, fmtBytes, fmtNumber } from "./util";

const DELIMS = [",", ";", "\t", "|"];
const ENCODINGS = ["utf-8", "utf-8-sig", "cp1252", "latin-1"];
const PAGE = 50;

function PreviewTable({ id, cleaned }: { id: string; cleaned: boolean }) {
  const { t } = useTranslation();
  const [data, setData] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    async (offset: number) => {
      setBusy(true);
      try {
        const page = await api<Preview>(`/api/datasets/${id}/preview/?offset=${offset}&limit=${PAGE}${cleaned ? "&cleaned=1" : ""}`);
        setData((old) => (old && offset > 0 ? { ...page, columns: old.columns, rows: [...old.rows, ...page.rows], offset: 0 } : page));
      } catch (e) {
        setError(apiMessage(t, e));
      } finally {
        setBusy(false);
      }
    },
    [id, t, cleaned],
  );
  useEffect(() => {
    void load(0);
  }, [load]);

  if (error)
    return (
      <p role="alert" className="form-alert">
        {error}
      </p>
    );
  if (!data) return <p className="muted">…</p>;
  return (
    <div className="glass preview-box">
      <div className="table-scroll" tabIndex={0}>
        <table className="data-table">
          <thead>
            <tr>
              <th className="rownum">#</th>
              {data.columns.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((r, i) => (
              <tr key={i}>
                <td className="rownum">{i + 1}</td>
                {r.map((v, j) => (
                  <td key={j} className={v === null ? "nil" : typeof v === "number" ? "num" : ""}>
                    {v === null ? "∅" : typeof v === "number" ? fmtNumber(v, 6) : String(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="preview-foot">
        <span className="muted">{t("data.dataset.previewCount", { shown: fmtNumber(data.rows.length, 0), total: fmtNumber(data.total, 0) })}</span>
        {data.rows.length < data.total && (
          <button className="btn" type="button" disabled={busy} onClick={() => void load(data.rows.length)}>
            {t("data.dataset.previewMore")}
          </button>
        )}
      </div>
    </div>
  );
}

export default function DatasetPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const navigate = useNavigate();
  const [ds, setDs] = useState<Dataset | null>(null);
  const [failed, setFailed] = useState(false);
  const [tab, setTab] = useState<"columns" | "clean" | "charts" | "model" | "preview">("columns");
  const [clean, setClean] = useState<CleanState | null>(null);
  const [showOriginal, setShowOriginal] = useState(false);
  const [onlyIssues, setOnlyIssues] = useState(false);
  const [error, setError] = useState("");
  const [applying, setApplying] = useState(false);
  const [draft, setDraft] = useState<{ sheet?: string; delimiter?: string; encoding?: string }>({});
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");

  useEffect(() => {
    api<Dataset>(`/api/datasets/${id}/`)
      .then((d) => {
        setDs(d);
        setDraft(d.options);
        setTitle(d.name);
      })
      .catch(() => setFailed(true));
    api<CleanState>(`/api/datasets/${id}/clean/`).then(setClean).catch(() => setClean(null));
  }, [id]);

  function onClean(s: CleanState) {
    setClean(s);
    setDs((d) => (d ? { ...d, steps_count: s.steps.length } : d));
    setPreviewKey((k) => k + 1);
  }

  async function patch(body: Record<string, string>, apply = false) {
    setError("");
    if (apply) setApplying(true);
    try {
      const d = await api<Dataset>(`/api/datasets/${id}/`, { method: "PATCH", body });
      setDs(d);
      setDraft(d.options);
      setEditing(false);
      setPreviewKey((k) => k + 1);
      api<CleanState>(`/api/datasets/${id}/clean/`).then(setClean).catch(() => setClean(null));
    } catch (e) {
      setError(apiMessage(t, e));
    } finally {
      setApplying(false);
    }
  }
  const [previewKey, setPreviewKey] = useState(0);

  async function remove() {
    if (!ds || !window.confirm(t("data.dataset.deleteConfirm"))) return;
    try {
      await api(`/api/datasets/${id}/`, { method: "DELETE" });
      navigate(`/app/projects/${ds.project}`, { replace: true });
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }

  if (failed)
    return (
      <div className="page">
        <div className="glass empty">
          <p>{t("data.dataset.loadError")}</p>
          <Link to="/app/projects">{t("data.project.all")}</Link>
        </div>
      </div>
    );
  if (!ds) return <div className="page" aria-busy="true" />;

  const cleanedView = Boolean(clean && clean.steps.length > 0 && !showOriginal);
  const p = cleanedView && clean ? clean.profile : ds.profile;
  const columns = onlyIssues ? p.columns.filter((c) => c.warnings.length) : p.columns;
  const changed = draft.sheet !== ds.options.sheet || draft.delimiter !== ds.options.delimiter || draft.encoding !== ds.options.encoding;

  return (
    <div className="page">
      <Link className="crumb" to={`/app/projects/${ds.project}`}>
        ← {t("data.dataset.back")}
      </Link>
      <header className="page-head row">
        {editing ? (
          <form className="inline-edit" onSubmit={(e) => { e.preventDefault(); void patch({ name: title }); }}>
            <input aria-label={t("data.dataset.rename")} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} autoFocus />
            <button className="btn-primary" type="submit" disabled={!title.trim()}>
              {t("data.project.save")}
            </button>
            <button className="btn" type="button" onClick={() => { setEditing(false); setTitle(ds.name); }}>
              {t("data.project.cancel")}
            </button>
          </form>
        ) : (
          <>
            <div>
              <h1>{ds.name}</h1>
              <p className="muted">
                {ds.original_name} · {fmtBytes(ds.size_bytes)}
              </p>
            </div>
            <div className="actions">
              <button className="btn" type="button" onClick={() => setEditing(true)}>
                {t("data.dataset.rename")}
              </button>
              <button className="btn danger" type="button" onClick={() => void remove()}>
                {t("data.dataset.delete")}
              </button>
            </div>
          </>
        )}
      </header>

      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}

      <dl className="tiles">
        <div className="glass tile">
          <dd>{fmtNumber(p.n_rows, 0)}</dd>
          <dt>{t("data.dataset.rows")}</dt>
        </div>
        <div className="glass tile">
          <dd>{p.n_cols}</dd>
          <dt>{t("data.dataset.columns")}</dt>
        </div>
        <div className="glass tile">
          <dd>{fmtNumber(p.completeness_pct, 1)} %</dd>
          <dt>{t("data.dataset.completeness")}</dt>
        </div>
        <div className={`glass tile ${p.duplicate_rows ? "warn" : ""}`}>
          <dd>{fmtNumber(p.duplicate_rows, 0)}</dd>
          <dt>{t("data.dataset.duplicates")}</dt>
        </div>
        <div className={`glass tile ${p.issues ? "warn" : ""}`}>
          <dd>{p.issues}</dd>
          <dt>{t("data.dataset.issues")}</dt>
        </div>
      </dl>

      <details className="glass read-opts">
        <summary>{t("data.dataset.readTitle")}</summary>
        <p className="muted">{t("data.dataset.readText")}</p>
        <div className="opts">
          {ds.fmt === "xlsx" && ds.sheets.length > 0 && (
            <label>
              {t("data.dataset.sheet")}
              <select value={draft.sheet ?? ""} onChange={(e) => setDraft({ ...draft, sheet: e.target.value })}>
                {ds.sheets.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
          )}
          {ds.fmt === "csv" && (
            <>
              <label>
                {t("data.dataset.delimiter")}
                <select value={draft.delimiter ?? ","} onChange={(e) => setDraft({ ...draft, delimiter: e.target.value })}>
                  {DELIMS.map((d) => (
                    <option key={d} value={d}>
                      {t(`data.dataset.delims.${d}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t("data.dataset.encoding")}
                <select value={draft.encoding ?? "utf-8"} onChange={(e) => setDraft({ ...draft, encoding: e.target.value })}>
                  {ENCODINGS.map((d) => (
                    <option key={d} value={d}>
                      {t(`data.dataset.encs.${d}`)}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
          <button className="btn-primary" type="button" disabled={!changed || applying} onClick={() => void patch(draft as Record<string, string>, true)}>
            {applying ? t("data.dataset.applying") : t("data.dataset.apply")}
          </button>
        </div>
      </details>

      {p.duplicate_rows > 0 && (
        <p className="notice">
          <strong>{t("data.dataset.duplicatesTitle")} : {fmtNumber(p.duplicate_rows, 0)}.</strong> {t("data.dataset.duplicatesHint")}
        </p>
      )}

      <div className="tabs-row">
        <div className="tabs small" role="tablist">
          {(["columns", "clean", "charts", "model", "preview"] as const).map((k) => (
            <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}>
              {t(k === "columns" ? "data.dataset.tabColumns" : k === "clean" ? "data.clean.tab" : k === "charts" ? "data.charts.tab" : k === "model" ? "data.ml.tab" : "data.dataset.tabPreview")}
              {k === "clean" && clean && clean.steps.length > 0 && <span className="count-dot">{clean.steps.length}</span>}
            </button>
          ))}
        </div>
        {tab !== "clean" && clean && clean.steps.length > 0 && (
          <div className="filter" role="group" aria-label={t("data.clean.view")}>
            <button type="button" aria-pressed={!showOriginal} onClick={() => setShowOriginal(false)}>
              {t("data.clean.viewCleaned")}
            </button>
            <button type="button" aria-pressed={showOriginal} onClick={() => setShowOriginal(true)}>
              {t("data.clean.viewOriginal")}
            </button>
          </div>
        )}
        {tab === "columns" && (
          <div className="filter" role="group">
            <button type="button" aria-pressed={!onlyIssues} onClick={() => setOnlyIssues(false)}>
              {t("data.dataset.all")}
            </button>
            <button type="button" aria-pressed={onlyIssues} onClick={() => setOnlyIssues(true)}>
              {t("data.dataset.withIssues")}
            </button>
          </div>
        )}
      </div>

      {tab === "clean" ? (
        clean ? (
          <CleanPanel id={ds.id} projectId={ds.project} state={clean} onState={onClean} />
        ) : (
          <p className="muted">…</p>
        )
      ) : tab === "charts" ? (
        clean ? (
          <ChartsPanel id={ds.id} columns={clean.profile.columns} refreshKey={`${clean.steps.length}-${clean.n_rows}-${clean.n_cols}`} />
        ) : (
          <p className="muted">…</p>
        )
      ) : tab === "model" ? (
        clean ? (
          <ModelsPanel id={ds.id} columns={clean.profile.columns} />
        ) : (
          <p className="muted">…</p>
        )
      ) : tab === "columns" ? (
        <>
          <div className="col-grid">
            {columns.map((c) => (
              <ColumnCard key={c.name} col={c} rows={p.n_rows} />
            ))}
          </div>
          <p className="muted next-note">{t("data.dataset.nextStep")}</p>
        </>
      ) : (
        <PreviewTable key={`${previewKey}-${cleanedView}`} id={ds.id} cleaned={cleanedView} />
      )}
    </div>
  );
}
