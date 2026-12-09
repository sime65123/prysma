import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api";
import ChartView from "./ChartView";
import type { ChartData, ColumnProfile, SavedChart, Suggested } from "./types";
import { apiMessage, chartTitle, type ChartSpec } from "./util";

const KINDS = ["bar", "line", "area", "pie", "scatter", "histogram"] as const;
const FNS = ["count", "mean", "sum", "median", "min", "max"] as const;

export function ChartCard({ chart, onDelete, onRename, action }: { chart: SavedChart; onDelete?: () => void; onRename?: (title: string) => void; action?: React.ReactNode }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(chart.title);
  return (
    <article className="glass chart-card">
      <header>
        {editing ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (title.trim()) onRename?.(title.trim());
              setEditing(false);
            }}
          >
            <input autoFocus value={title} maxLength={120} aria-label={t("data.charts.titleLabel")} onChange={(e) => setTitle(e.target.value)} onBlur={() => setEditing(false)} />
          </form>
        ) : (
          <h3>{chart.title}</h3>
        )}
        <div className="chart-actions">
          {action}
          {onRename && !editing && (
            <button className="btn small" type="button" onClick={() => { setTitle(chart.title); setEditing(true); }}>
              {t("data.charts.rename")}
            </button>
          )}
          {onDelete && (
            <button className="btn small" type="button" onClick={onDelete}>
              {t("data.charts.delete")}
            </button>
          )}
        </div>
      </header>
      {chart.dataset_name && <p className="muted chart-from">{chart.dataset_name}</p>}
      {chart.error ? <p className="notice">{t(`data.charts.errors.${chart.error.code}`, { defaultValue: t("data.errors.unknown"), column: chart.error.column })}</p> : chart.data ? <ChartView data={chart.data} spec={chart.spec} /> : <div className="chart-box" aria-busy="true" />}
    </article>
  );
}

function Builder({ id, columns, onSaved }: { id: string; columns: ColumnProfile[]; onSaved: () => void }) {
  const { t } = useTranslation();
  const numeric = columns.filter((c) => c.kind === "numeric").map((c) => c.name);
  const all = columns.map((c) => c.name);
  const [kind, setKind] = useState<ChartSpec["kind"]>("bar");
  const [x, setX] = useState("");
  const [y, setY] = useState("");
  const [fn, setFn] = useState("count");
  const [col, setCol] = useState("");
  const [bucket, setBucket] = useState("month");
  const [series, setSeries] = useState("");
  const [stack, setStack] = useState(false);
  const [sort, setSort] = useState("value_desc");
  const [limit, setLimit] = useState(20);
  const [title, setTitle] = useState("");
  const [data, setData] = useState<ChartData | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const xs = kind === "scatter" || kind === "histogram" ? numeric : all;
  useEffect(() => setX((v) => (xs.includes(v) ? v : xs[0] ?? "")), [kind, xs.join("\u0000")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setY((v) => (numeric.includes(v) && v !== x ? v : numeric.find((n) => n !== x) ?? "")), [x, numeric.join("\u0000")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setCol((v) => (numeric.includes(v) ? v : numeric[0] ?? "")), [numeric.join("\u0000")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setData(null), [kind, x, y, fn, col, bucket, series, stack, sort, limit]);
  useEffect(() => setSort(kind === "line" || kind === "area" ? "label" : "value_desc"), [kind]);
  useEffect(() => setLimit(kind === "pie" ? 8 : 20), [kind]);

  const usesMetric = kind === "bar" || kind === "pie" || kind === "line" || kind === "area";
  const timeline = kind === "line" || kind === "area";
  const canSplit = kind === "bar" || timeline;
  const xKind = columns.find((c) => c.name === x)?.kind;
  const spec: ChartSpec = {
    kind,
    x,
    ...(kind === "scatter" ? { y } : {}),
    ...(usesMetric ? { metric: fn === "count" ? { fn } : { fn, column: col } } : {}),
    ...(timeline && xKind === "datetime" ? { bucket } : {}),
    ...(canSplit && series && series !== x ? { series, ...(stack && (kind === "bar" || kind === "area") ? { stack: true } : {}) } : {}),
    ...((kind === "bar" || kind === "pie" || (timeline && xKind !== "datetime" && xKind !== "numeric")) ? { sort: sort as ChartSpec["sort"], limit } : {}),
  };

  async function preview() {
    setBusy(true);
    setError("");
    try {
      setData(await api<ChartData>(`/api/datasets/${id}/charts/preview/`, { method: "POST", body: { spec } }));
    } catch (e) {
      setData(null);
      setError(apiMessage(t, e));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    setBusy(true);
    try {
      await api(`/api/datasets/${id}/charts/`, { method: "POST", body: { title: title.trim() || chartTitle(t, spec), spec } });
      setTitle("");
      setData(null);
      onSaved();
    } catch (e) {
      setError(apiMessage(t, e));
    } finally {
      setBusy(false);
    }
  }
  const pick = (value: string, set: (v: string) => void, label: string, options: string[]) => (
    <label>
      {label}
      <select value={value} onChange={(e) => set(e.target.value)}>
        {options.map((o) => (
          <option key={o} value={o}>
            {o || t("data.charts.none")}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <section className="glass manual">
      <h3>{t("data.charts.builder")}</h3>
      <p className="muted">{t("data.charts.builderHelp")}</p>
      <div className="kind-cards" role="radiogroup" aria-label={t("data.charts.kind")}>
        {KINDS.map((k) => (
          <button key={k} type="button" role="radio" aria-checked={kind === k} className={`kind ${kind === k ? "on" : ""}`} onClick={() => setKind(k)}>
            <strong>{t(`data.charts.kinds.${k}`)}</strong>
            <span>{t(`data.charts.kindHelp.${k}`)}</span>
          </button>
        ))}
      </div>
      <div className="opts">
        {pick(x, setX, t(kind === "scatter" ? "data.charts.xAxis" : kind === "histogram" ? "data.charts.column" : kind === "line" ? "data.charts.over" : "data.charts.groupBy"), xs)}
        {kind === "scatter" && pick(y, setY, t("data.charts.yAxis"), numeric.filter((n) => n !== x))}
        {usesMetric && (
          <>
            <label>
              {t("data.charts.measure")}
              <select value={fn} onChange={(e) => setFn(e.target.value)}>
                {FNS.map((f) => (
                  <option key={f} value={f}>
                    {t(`data.charts.fnsLong.${f}`)}
                  </option>
                ))}
              </select>
            </label>
            {fn !== "count" && pick(col, setCol, t("data.charts.ofColumn"), numeric)}
          </>
        )}
        {canSplit && pick(series, setSeries, t("data.charts.split"), ["", ...all.filter((n) => n !== x)])}
        {spec.sort && (
          <>
            <label>
              {t("data.charts.sort")}
              <select value={sort} onChange={(e) => setSort(e.target.value)}>
                {["value_desc", "value_asc", "label"].map((k) => (
                  <option key={k} value={k}>
                    {t(`data.charts.sorts.${k}`)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("data.charts.limit")}
              <input type="number" min={1} max={50} value={limit} onChange={(e) => setLimit(Math.min(50, Math.max(1, Number(e.target.value) || 1)))} />
            </label>
          </>
        )}
        {series && canSplit && kind !== "line" && (
          <label className="check">
            <input type="checkbox" checked={stack} onChange={(e) => setStack(e.target.checked)} /> {t("data.charts.stack")}
          </label>
        )}
        {spec.bucket && (
          <label>
            {t("data.charts.bucket")}
            <select value={bucket} onChange={(e) => setBucket(e.target.value)}>
              {["day", "month", "year"].map((b) => (
                <option key={b} value={b}>
                  {t(`data.charts.buckets.${b}`)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button className="btn" type="button" disabled={busy || !x} onClick={() => void preview()}>
          {t("data.charts.preview")}
        </button>
      </div>
      {data && (
        <>
          <ChartView data={data} spec={spec} />
          <div className="opts">
            <label>
              {t("data.charts.titleLabel")}
              <input value={title} maxLength={120} placeholder={chartTitle(t, spec)} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <button className="btn-primary" type="button" disabled={busy} onClick={() => void save()}>
              {t("data.charts.save")}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export default function ChartsPanel({ id, columns, refreshKey }: { id: string; columns: ColumnProfile[]; refreshKey: string }) {
  const { t } = useTranslation();
  const [saved, setSaved] = useState<SavedChart[] | null>(null);
  const [sugg, setSugg] = useState<Suggested[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const list = await api<SavedChart[]>(`/api/datasets/${id}/charts/`);
      setSaved(list);
      const full = await Promise.all(list.map((c) => api<SavedChart>(`/api/charts/${c.id}/`).catch(() => c)));
      setSaved(full);
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }, [id, t]);
  const loadSuggestions = useCallback(() => {
    api<Suggested[]>(`/api/datasets/${id}/charts/suggestions/`).then(setSugg).catch(() => setSugg([]));
  }, [id]);

  useEffect(() => {
    void load();
    loadSuggestions();
  }, [load, loadSuggestions, refreshKey]);

  async function remove(c: SavedChart) {
    if (!window.confirm(t("data.charts.confirmDelete", { title: c.title }))) return;
    try {
      await api(`/api/charts/${c.id}/`, { method: "DELETE" });
      await load();
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }
  async function rename(c: SavedChart, title: string) {
    try {
      await api(`/api/charts/${c.id}/`, { method: "PATCH", body: { title } });
      await load();
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }
  async function keep(s: Suggested) {
    try {
      await api(`/api/datasets/${id}/charts/`, { method: "POST", body: { title: chartTitle(t, s.spec), spec: s.spec } });
      await load();
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }
  const already = (s: Suggested) => (saved ?? []).some((c) => JSON.stringify(c.spec) === JSON.stringify(s.spec));

  return (
    <div className="charts-panel">
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}
      <section>
        <h2 className="section-h">{t("data.charts.mine")}</h2>
        {saved && saved.length === 0 && <p className="muted">{t("data.charts.noneYet")}</p>}
        <div className="chart-grid">
          {(saved ?? []).map((c) => (
            <ChartCard key={c.id} chart={c} onDelete={() => void remove(c)} onRename={(title) => void rename(c, title)} />
          ))}
        </div>
      </section>

      <Builder id={id} columns={columns} onSaved={() => void load()} />

      <section>
        <h2 className="section-h">{t("data.charts.suggested")}</h2>
        <p className="muted">{t("data.charts.suggestedHelp")}</p>
        {sugg && sugg.length === 0 && <p className="muted">{t("data.charts.noSuggestion")}</p>}
        <div className="chart-grid">
          {(sugg ?? []).map((s, i) => (
            <ChartCard
              key={i}
              chart={{ id: -i - 1, dataset: id, title: chartTitle(t, s.spec), spec: s.spec, data: s.data }}
              action={
                <button className="btn small" type="button" disabled={already(s)} onClick={() => void keep(s)}>
                  {already(s) ? t("data.charts.kept") : t("data.charts.keep")}
                </button>
              }
            />
          ))}
        </div>
      </section>
    </div>
  );
}
