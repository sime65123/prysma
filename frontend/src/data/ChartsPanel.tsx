import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api";
import ChartView from "./ChartView";
import type { ChartData, ColumnProfile, SavedChart, Suggested } from "./types";
import { apiMessage, chartTitle, type ChartSpec } from "./util";

const KINDS = ["bar", "line", "area", "pie", "scatter", "histogram", "boxplot", "heatmap"] as const;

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

const OPS = ["eq", "ne", "in", "gt", "gte", "lt", "lte", "contains", "isnull", "notnull"] as const;
type FilterRow = { column: string; op: string; value: string };
type MetricRow = { fn: string; column: string };

function Builder({ id, columns, onSaved }: { id: string; columns: ColumnProfile[]; onSaved: () => void }) {
  const { t } = useTranslation();
  const numeric = columns.filter((c) => c.kind === "numeric").map((c) => c.name);
  const all = columns.map((c) => c.name);
  const kindOf = (n: string) => columns.find((c) => c.name === n)?.kind;
  const [kind, setKind] = useState<ChartSpec["kind"]>("bar");
  const [x, setX] = useState("");
  const [y, setY] = useState("");
  const [size, setSize] = useState("");
  const [metrics, setMetrics] = useState<MetricRow[]>([{ fn: "count", column: "" }]);
  const [bucket, setBucket] = useState("month");
  const [series, setSeries] = useState("");
  const [stack, setStack] = useState(false);
  const [sort, setSort] = useState("value_desc");
  const [limit, setLimit] = useState(20);
  const [filters, setFilters] = useState<FilterRow[]>([]);
  const [title, setTitle] = useState("");
  const [data, setData] = useState<ChartData | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const grouped = kind === "bar" || kind === "pie" || kind === "line" || kind === "area";
  const timeline = kind === "line" || kind === "area";
  const xs = kind === "scatter" || kind === "histogram" ? numeric : all;
  const key = numeric.join("\u0000") + "|" + all.join("\u0000");

  useEffect(() => setX((v) => (xs.includes(v) ? v : xs[0] ?? "")), [kind, key]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const pool = kind === "heatmap" ? all : numeric;
    setY((v) => (pool.includes(v) && v !== x ? v : pool.find((n) => n !== x) ?? ""));
  }, [kind, x, key]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setMetrics((ms) => ms.map((m) => (m.fn === "count" || numeric.includes(m.column) ? m : { ...m, column: numeric[0] ?? "" }))), [key]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setData(null), [kind, x, y, size, metrics, bucket, series, stack, sort, limit, filters]);
  useEffect(() => setSort(timeline ? "label" : "value_desc"), [kind]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setLimit(kind === "pie" ? 8 : kind === "heatmap" || kind === "boxplot" ? 12 : 20);
    setMetrics((ms) => (kind === "pie" || kind === "heatmap" ? ms.slice(0, 1).map((m) => (m.fn === "raw" ? { fn: "count", column: "" } : m)) : ms));
    setSeries("");
  }, [kind]);

  const raw = metrics[0]?.fn === "raw";
  const multi = metrics.length > 1;
  const canRaw = (kind === "bar" || timeline) && metrics.length === 1;
  const canSplit = (kind === "bar" || timeline) && !multi && !raw;
  const canMulti = (kind === "bar" || timeline) && !series && !raw;
  const dated = timeline && kindOf(x) === "datetime";
  const showSort = kind === "bar" || kind === "pie" || (timeline && !dated && kindOf(x) !== "numeric");
  const toMetric = (m: MetricRow) => (m.fn === "count" ? { fn: "count" } : { fn: m.fn, column: m.column });

  const filterSpec = filters
    .filter((f) => f.column && (f.op === "isnull" || f.op === "notnull" || f.value.trim() !== ""))
    .map((f) => {
      if (f.op === "isnull" || f.op === "notnull") return { column: f.column, op: f.op };
      if (f.op === "in") return { column: f.column, op: f.op, value: f.value.split(",").map((s) => s.trim()).filter(Boolean) };
      const num = kindOf(f.column) === "numeric" && f.op !== "contains";
      return { column: f.column, op: f.op, value: num && !Number.isNaN(Number(f.value)) ? Number(f.value) : f.value.trim() };
    });

  const spec: ChartSpec = { kind, ...(filterSpec.length ? { filters: filterSpec } : {}) };
  if (kind === "scatter") Object.assign(spec, { x, y, ...(size ? { size } : {}), ...(series ? { series } : {}) });
  else if (kind === "histogram") Object.assign(spec, { x, bins: 12 });
  else if (kind === "boxplot") Object.assign(spec, { y, ...(x && x !== y ? { x } : {}), limit });
  else if (kind === "heatmap") Object.assign(spec, { x, y, metric: toMetric(metrics[0]), limit });
  else {
    Object.assign(spec, { x });
    if (multi) spec.metrics = metrics.map(toMetric);
    else spec.metric = toMetric(metrics[0]);
    if (dated) spec.bucket = bucket;
    if (canSplit && series && series !== x) {
      spec.series = series;
      if (stack && kind !== "line") spec.stack = true;
    }
    if (multi && stack && kind !== "line") spec.stack = true;
    if (showSort || raw) Object.assign(spec, { sort: sort as ChartSpec["sort"], limit: raw ? Math.min(limit, 200) : limit });
  }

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
  const pick = (value: string, set: (v: string) => void, label: string, options: string[], hint?: string) => (
    <label title={hint}>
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
  const fns = [...(canRaw ? ["raw"] : []), "count", "mean", "sum", "median", "min", "max"];
  const setMetric = (i: number, patch: Partial<MetricRow>) => setMetrics(metrics.map((m, j) => (j === i ? { ...m, ...patch } : m)));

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
        {kind === "boxplot" ? (
          <>
            {pick(y, setY, t("data.charts.axisYValues"), numeric)}
            {pick(x === y ? "" : x, setX, t("data.charts.axisXGroups"), ["", ...all.filter((n) => n !== y)])}
          </>
        ) : (
          <>
            {pick(x, setX, kind === "histogram" ? t("data.charts.column") : t("data.charts.axisX"), xs)}
            {(kind === "scatter" || kind === "heatmap") && pick(y, setY, t("data.charts.axisY"), (kind === "heatmap" ? all : numeric).filter((n) => n !== x))}
          </>
        )}
        {kind === "scatter" && pick(size, setSize, t("data.charts.size"), ["", ...numeric.filter((n) => n !== x && n !== y)])}
        {kind === "scatter" && pick(series, setSeries, t("data.charts.colorBy"), ["", ...all])}
        {kind === "boxplot" && (
          <label>
            {t("data.charts.limit")}
            <input type="number" min={1} max={50} value={limit} onChange={(e) => setLimit(Math.min(50, Math.max(1, Number(e.target.value) || 1)))} />
          </label>
        )}
      </div>

      {(grouped || kind === "heatmap") && (
        <div className="metrics">
          <h4>{t("data.charts.axisYMeasures")}</h4>
          {metrics.map((m, i) => (
            <div className="opts" key={i}>
              <label>
                {t("data.charts.measure")}
                <select value={m.fn} onChange={(e) => setMetric(i, { fn: e.target.value, column: e.target.value === "count" ? "" : m.column || numeric[0] || "" })}>
                  {fns.map((f) => (
                    <option key={f} value={f}>
                      {t(`data.charts.fnsLong.${f}`)}
                    </option>
                  ))}
                </select>
              </label>
              {m.fn !== "count" && pick(m.column, (v) => setMetric(i, { column: v }), t("data.charts.ofColumn"), numeric)}
              {metrics.length > 1 && (
                <button className="btn small" type="button" onClick={() => setMetrics(metrics.filter((_, j) => j !== i))}>
                  {t("data.charts.remove")}
                </button>
              )}
            </div>
          ))}
          {canMulti && metrics.length < 4 && (
            <button className="btn small" type="button" onClick={() => setMetrics([...metrics, { fn: "mean", column: numeric[0] ?? "" }])}>
              + {t("data.charts.addMeasure")}
            </button>
          )}
          {raw && <p className="muted">{t("data.charts.rawHelp")}</p>}
        </div>
      )}

      <div className="opts">
        {canSplit && pick(series, setSeries, t("data.charts.split"), ["", ...all.filter((n) => n !== x)])}
        {showSort && (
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
        )}
        {(showSort || raw || kind === "heatmap") && (
          <label>
            {t("data.charts.limit")}
            <input type="number" min={1} max={raw ? 200 : 50} value={limit} onChange={(e) => setLimit(Math.min(raw ? 200 : 50, Math.max(1, Number(e.target.value) || 1)))} />
          </label>
        )}
        {(series || multi) && (kind === "bar" || kind === "area") && (
          <label className="check">
            <input type="checkbox" checked={stack} onChange={(e) => setStack(e.target.checked)} /> {t("data.charts.stack")}
          </label>
        )}
        {dated && (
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

      <div className="metrics">
        <h4>{t("data.charts.filters")}</h4>
        {filters.length === 0 && <p className="muted">{t("data.charts.filtersHelp")}</p>}
        {filters.map((f, i) => (
          <div className="opts" key={i}>
            {pick(f.column, (v) => setFilters(filters.map((r, j) => (j === i ? { ...r, column: v } : r))), t("data.charts.filterColumn"), all)}
            <label>
              {t("data.charts.filterOp")}
              <select value={f.op} onChange={(e) => setFilters(filters.map((r, j) => (j === i ? { ...r, op: e.target.value } : r)))}>
                {OPS.map((o) => (
                  <option key={o} value={o}>
                    {t(`data.charts.ops.${o}`)}
                  </option>
                ))}
              </select>
            </label>
            {f.op !== "isnull" && f.op !== "notnull" && (
              <label>
                {t("data.charts.filterValue")}
                <input value={f.value} maxLength={200} placeholder={f.op === "in" ? t("data.charts.filterListHint") : ""} onChange={(e) => setFilters(filters.map((r, j) => (j === i ? { ...r, value: e.target.value } : r)))} />
              </label>
            )}
            <button className="btn small" type="button" onClick={() => setFilters(filters.filter((_, j) => j !== i))}>
              {t("data.charts.remove")}
            </button>
          </div>
        ))}
        {filters.length < 5 && (
          <button className="btn small" type="button" onClick={() => setFilters([...filters, { column: all[0] ?? "", op: "eq", value: "" }])}>
            + {t("data.charts.addFilter")}
          </button>
        )}
      </div>

      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button className="btn" type="button" disabled={busy || (!x && kind !== "boxplot") || (kind === "boxplot" && !y)} onClick={() => void preview()}>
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
