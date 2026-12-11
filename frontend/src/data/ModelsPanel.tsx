import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api";
import ChartView from "./ChartView";
import type { ColumnProfile, MlModel, MlPlan, MlPrediction } from "./types";
import type { TFunction } from "i18next";
import { apiMessage, fmtNumber } from "./util";

const csrf = () => document.cookie.match(/csrftoken=([^;]+)/)?.[1] ?? "";

function mlError(t: TFunction, e: { code: string; [k: string]: unknown }) {
  return t(`data.ml.errors.${e.code}`, { defaultValue: t("data.errors.unknown"), ...e });
}

function Results({ m }: { m: MlModel }) {
  const { t } = useTranslation();
  const reg = m.task === "regression";
  const x = m.metrics ?? {};
  const bars = (m.importance ?? []).slice(0, 10);
  return (
    <div className="ml-results">
      <div className={`verdict v-${m.verdict}`}>
        <strong>{t(`data.ml.verdict.${m.verdict}`)}</strong>
        <span>{t(`data.ml.verdictHelp.${m.verdict}`)}</span>
      </div>
      {(m.alerts ?? []).map((a) => (
        <p key={a} className="notice">
          {t(`data.ml.alerts.${a}`)}
        </p>
      ))}

      <h4>{t("data.ml.quality")}</h4>
      {reg ? (
        <ul className="report">
          <li>{t("data.ml.r2", { value: fmtNumber(x.r2 * 100, 0) })}</li>
          <li>{t("data.ml.mae", { value: fmtNumber(x.mae, 0), base: fmtNumber(x.baseline_mae, 0) })}</li>
        </ul>
      ) : (
        <ul className="report">
          <li>{t("data.ml.accuracy", { value: fmtNumber(x.accuracy * 100, 0), base: fmtNumber(x.baseline_accuracy * 100, 0) })}</li>
          <li>{t("data.ml.f1", { value: fmtNumber(x.f1_macro * 100, 0) })}</li>
        </ul>
      )}
      <p className="muted">{t("data.ml.heldOut")}</p>

      {bars.length > 0 && (
        <>
          <h4>{t("data.ml.importance")}</h4>
          <p className="muted">{t("data.ml.importanceHelp")}</p>
          <ChartView data={{ kind: "bar", labels: bars.map((b) => b.name), values: bars.map((b) => Math.round(b.share * 1000) / 10) }} spec={{ kind: "bar", x: "", metric: { fn: "sum", column: t("data.ml.percent") } }} />
        </>
      )}

      {reg && m.fit && (
        <>
          <h4>{t("data.ml.fitTitle")}</h4>
          <p className="muted">{t("data.ml.fitHelp")}</p>
          <ChartView data={{ kind: "scatter", points: m.fit, total: m.fit.length, correlation: null }} spec={{ kind: "scatter", x: t("data.ml.real"), y: t("data.ml.predicted") }} />
        </>
      )}
      {!reg && m.confusion && (
        <>
          <h4>{t("data.ml.confusion")}</h4>
          <p className="muted">{t("data.ml.confusionHelp")}</p>
          <ChartView
            data={{ kind: "heatmap", x_labels: m.confusion.labels, y_labels: m.confusion.labels, cells: m.confusion.matrix.flatMap((row, yi) => row.map((v, xi) => [xi, yi, v] as [number, number, number])), min: 0, max: Math.max(...m.confusion.matrix.flat()) }}
            spec={{ kind: "heatmap", x: t("data.ml.predicted"), y: t("data.ml.real") }}
          />
        </>
      )}

      <details>
        <summary>{t("data.ml.details")}</summary>
        <p className="muted">{t("data.ml.rowsUsed", { rows: fmtNumber(m.rows_used ?? 0, 0), cols: m.features?.length ?? 0 })}</p>
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("data.ml.modelName")}</th>
              <th>{t("data.ml.score")}</th>
            </tr>
          </thead>
          <tbody>
            {(m.models ?? []).map((r) => (
              <tr key={r.name} className={r.best ? "best-row" : ""}>
                <td>
                  {t(`data.ml.families.${r.family}`)}
                  {r.best && ` — ${t("data.ml.chosen")}`}
                </td>
                <td className="num">{r.cv_score !== undefined ? fmtNumber(r.cv_score * 100, 1) + " %" : t(r.skipped ? "data.ml.skipped" : "data.ml.failed")}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {(m.excluded ?? []).length > 0 && (
          <p className="muted">
            {t("data.ml.excluded")} {(m.excluded ?? []).map((e) => `${e.name} (${t(`data.ml.reasons.${e.reason}`)})`).join(", ")}
          </p>
        )}
      </details>
    </div>
  );
}

function Predict({ m }: { m: MlModel }) {
  const { t } = useTranslation();
  const cols = m.columns ?? {};
  const [vals, setVals] = useState<Record<string, string>>({});
  const [out, setOut] = useState<MlPrediction | null>(null);
  const [error, setError] = useState("");
  const [fileMsg, setFileMsg] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  async function run() {
    setError("");
    const row: Record<string, string | number | null> = {};
    for (const [k, v] of Object.entries(vals)) {
      if (v === "") continue;
      row[k] = cols[k]?.kind === "number" ? Number(v) : v;
    }
    try {
      const r = await api<{ predictions: MlPrediction[] }>(`/api/models/${m.id}/predict/`, { method: "POST", body: { rows: [row] } });
      setOut(r.predictions[0]);
    } catch (e) {
      setOut(null);
      setError(apiMessage(t, e));
    }
  }
  async function sendFile(f: File) {
    setFileMsg("");
    const fd = new FormData();
    fd.append("file", f);
    const res = await fetch(`/api/models/${m.id}/predict/file/`, { method: "POST", body: fd, credentials: "same-origin", headers: { "X-CSRFToken": csrf() } });
    if (!res.ok) {
      const j = await res.json().catch(() => null);
      setFileMsg(t(`data.ml.fileErrors.${j?.errors?.file?.[0]?.code ?? "invalid_file"}`, { defaultValue: t("data.errors.unknown"), max_rows: j?.max_rows }));
      return;
    }
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = `${m.name}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    setFileMsg(t("data.ml.fileDone"));
  }

  return (
    <section className="glass manual">
      <h4>{t("data.ml.predictTitle")}</h4>
      <p className="muted">{t("data.ml.predictHelp", { target: m.target })}</p>
      <div className="opts">
        {Object.entries(cols).map(([name, c]) => (
          <label key={name}>
            {name}
            {c.kind === "category" ? (
              <select value={vals[name] ?? ""} onChange={(e) => setVals({ ...vals, [name]: e.target.value })}>
                <option value="">{t("data.ml.unknownValue")}</option>
                {c.values.map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            ) : (
              <input type={c.kind === "date" ? "date" : "number"} step="any" value={vals[name] ?? ""} placeholder={c.kind === "number" ? `${fmtNumber(c.median, 1)}` : ""} onChange={(e) => setVals({ ...vals, [name]: e.target.value })} />
            )}
          </label>
        ))}
      </div>
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button className="btn-primary" type="button" onClick={() => void run()}>
          {t("data.ml.predictBtn")}
        </button>
      </div>
      {out && (
        <div className="prediction" aria-live="polite">
          <span>{t("data.ml.predictionOf", { target: m.target })}</span>
          <strong>{typeof out.prediction === "number" ? fmtNumber(out.prediction, 2) : out.prediction}</strong>
          {typeof out.prediction === "number" && m.metrics?.mae !== undefined && <small>{t("data.ml.typicalError", { value: fmtNumber(m.metrics.mae, 0) })}</small>}
          {out.probabilities && (
            <ul className="report">
              {out.probabilities.map((p) => (
                <li key={p.label}>
                  {p.label} : {fmtNumber(p.p * 100, 0)} %
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <h4>{t("data.ml.fileTitle")}</h4>
      <p className="muted">{t("data.ml.fileHelp")}</p>
      <input ref={fileRef} type="file" accept=".csv,.xlsx" hidden onChange={(e) => e.target.files?.[0] && void sendFile(e.target.files[0])} />
      <div className="actions">
        <button className="btn" type="button" onClick={() => fileRef.current?.click()}>
          {t("data.ml.fileBtn")}
        </button>
      </div>
      {fileMsg && <p className="notice">{fileMsg}</p>}
    </section>
  );
}

export default function ModelsPanel({ id, columns }: { id: string; columns: ColumnProfile[] }) {
  const { t } = useTranslation();
  const [models, setModels] = useState<MlModel[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [target, setTarget] = useState("");
  const [plan, setPlan] = useState<MlPlan | null>(null);
  const [planError, setPlanError] = useState("");
  const [skip, setSkip] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const names = columns.map((c) => c.name);

  const load = useCallback(async () => {
    try {
      const list = await api<MlModel[]>(`/api/datasets/${id}/models/`);
      setModels(list);
      setOpen((o) => o ?? list.find((m) => m.status === "done")?.id ?? null);
      return list;
    } catch (e) {
      setError(apiMessage(t, e));
      return [];
    }
  }, [id, t]);
  useEffect(() => {
    void load();
  }, [load]);

  const running = models?.some((m) => m.status === "pending" || m.status === "running");
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void load(), 2000);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const [detail, setDetail] = useState<MlModel | null>(null);
  const doneKey = (models ?? []).find((m) => m.id === open)?.status;
  useEffect(() => {
    setDetail(null);
    if (open && doneKey === "done") api<MlModel>(`/api/models/${open}/`).then(setDetail).catch(() => undefined);
  }, [open, doneKey]);

  useEffect(() => {
    setPlan(null);
    setPlanError("");
    setSkip([]);
    if (!target) return;
    api<MlPlan>(`/api/datasets/${id}/ml/plan/`, { method: "POST", body: { target } })
      .then(setPlan)
      .catch((e) => setPlanError(apiMessage(t, e)));
  }, [target, id, t]);

  async function train() {
    if (!plan) return;
    setBusy(true);
    setError("");
    try {
      const features = plan.features.filter((f) => !skip.includes(f));
      const m = await api<MlModel>(`/api/datasets/${id}/models/`, { method: "POST", body: { target, features } });
      setOpen(m.id);
      await load();
    } catch (e) {
      setError(apiMessage(t, e));
    } finally {
      setBusy(false);
    }
  }
  async function remove(m: MlModel) {
    if (!window.confirm(t("data.ml.confirmDelete", { name: m.name }))) return;
    try {
      await api(`/api/models/${m.id}/`, { method: "DELETE" });
      if (open === m.id) setOpen(null);
      await load();
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }

  const current = (models ?? []).find((m) => m.id === open);
  return (
    <div className="charts-panel">
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}
      <section className="glass manual">
        <h3>{t("data.ml.newTitle")}</h3>
        <p className="muted">{t("data.ml.newHelp")}</p>
        <div className="opts">
          <label>
            {t("data.ml.target")}
            <select value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">{t("data.ml.pickTarget")}</option>
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        {planError && (
          <p role="alert" className="form-alert">
            {planError}
          </p>
        )}
        {plan && (
          <div className="plan">
            <p>
              <strong>{t(`data.ml.task.${plan.task}`)}</strong> {t(`data.ml.taskHelp.${plan.task}`, { target })}
              {plan.classes && ` (${plan.classes.slice(0, 6).join(", ")}${plan.classes.length > 6 ? "…" : ""})`}
            </p>
            <p className="muted">{t("data.ml.usable", { rows: fmtNumber(plan.rows, 0) })}</p>
            {plan.warnings.map((w) => (
              <p key={w} className="notice">
                {t(`data.ml.alerts.${w}`)}
              </p>
            ))}
            <fieldset className="picker">
              <legend>{t("data.ml.featuresUsed")}</legend>
              {plan.features.map((f) => (
                <label key={f} className={skip.includes(f) ? "" : "on"}>
                  <input type="checkbox" checked={!skip.includes(f)} onChange={(e) => setSkip(e.target.checked ? skip.filter((s) => s !== f) : [...skip, f])} />
                  {f}
                </label>
              ))}
            </fieldset>
            {plan.excluded.length > 0 && (
              <p className="muted">
                {t("data.ml.excluded")} {plan.excluded.map((e) => `${e.name} (${t(`data.ml.reasons.${e.reason}`)})`).join(", ")}
              </p>
            )}
            <div className="actions">
              <button className="btn-primary" type="button" disabled={busy || running || plan.features.length === skip.length} onClick={() => void train()}>
                {running ? t("data.ml.training") : t("data.ml.train")}
              </button>
            </div>
          </div>
        )}
      </section>

      {running && current && (current.status === "running" || current.status === "pending") && (
        <section className="glass manual" aria-live="polite">
          <p className="effect-line">{t("data.ml.progress", { stage: t(`data.ml.stages.${current.stage || "loading"}`, { defaultValue: t("data.ml.stages.loading") }) })}</p>
        </section>
      )}

      <section>
        <h2 className="section-h">{t("data.ml.mine")}</h2>
        {models && models.length === 0 && <p className="muted">{t("data.ml.none")}</p>}
        <ul className="dataset-list">
          {(models ?? []).map((m) => (
            <li key={m.id}>
              <div className={`glass dataset-card ${open === m.id ? "open" : ""}`}>
                <button type="button" className="ds-main linklike" onClick={() => setOpen(open === m.id ? null : m.id)} aria-expanded={open === m.id}>
                  <strong>{m.name}</strong>
                  <small>
                    {m.status === "done" ? `${t(`data.ml.task.${m.task}`)} · ${t(`data.ml.verdict.${m.verdict}`)}` : m.status === "failed" ? t("data.ml.failedStatus") : t("data.ml.training")}
                  </small>
                </button>
                <button className="btn small" type="button" onClick={() => void remove(m)}>
                  {t("data.charts.delete")}
                </button>
              </div>
            </li>
          ))}
        </ul>
        {current?.status === "failed" && current.error && <p className="notice">{mlError(t, current.error)}</p>}
        {detail && detail.id === open && (
          <>
            <Results m={detail} />
            <Predict m={detail} />
          </>
        )}
      </section>
    </div>
  );
}
