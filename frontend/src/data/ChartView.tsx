import { useTranslation } from "react-i18next";
import i18n from "../i18n";
import { Area, AreaChart, Bar, BarChart, Legend, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, ZAxis, XAxis, YAxis } from "recharts";
import type { Box, ChartData } from "./types";
import { fmtNumber, seriesLabel, type ChartSpec } from "./util";

const SLICES = ["var(--beam-1)", "var(--beam-2)", "var(--beam-3)", "var(--beam-4)", "var(--accent)", "var(--ink-soft)", "var(--ok)", "var(--bad)", "var(--rule)"];
const AXIS = { fontSize: 12, fill: "var(--ink-soft)" } as const;
const GRID = "var(--rule)";

/** Graduations d'axe courtes : 28 000 000 devient « 28 M ». */
function axis(v: unknown): string {
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? new Intl.NumberFormat(i18n.language, { notation: "compact", maximumFractionDigits: 1 }).format(n) : String(v);
}

function short(v: string | number, n = 14): string {
  const s = typeof v === "number" ? fmtNumber(v, 2) : v;
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
}

const tip = {
  contentStyle: { background: "var(--glass-bg-strong, var(--glass-bg))", border: "1px solid var(--glass-edge)", borderRadius: 12, color: "var(--ink)", backdropFilter: "blur(12px)" },
  itemStyle: { color: "var(--ink)" },
  labelStyle: { color: "var(--ink-soft)" },
} as const;

export default function ChartView({ data, spec, height = 260 }: { data: ChartData; spec: ChartSpec; height?: number }) {
  const { t } = useTranslation();
  const valueName = spec.metric && spec.metric.fn !== "count" ? `${t(`data.charts.fns.${spec.metric.fn}`)} · ${spec.metric.column}` : t("data.charts.rows");
  const fmt = (v: unknown) => fmtNumber(typeof v === "number" ? v : Number(v), 2);

  if (data.kind === "pie") {
    const rows = data.labels.map((l, i) => ({ name: String(l), value: data.values[i] }));
    return (
      <div className="chart-box" style={{ height }} role="img" aria-label={valueName}>
        <ResponsiveContainer>
          <PieChart>
            <Pie data={rows} dataKey="value" nameKey="name" innerRadius="48%" outerRadius="82%" paddingAngle={2} stroke="none" isAnimationActive={false}>
              {rows.map((_, i) => (
                <Cell key={i} fill={SLICES[i % SLICES.length]} />
              ))}
            </Pie>
            <Tooltip {...tip} formatter={fmt} />
          </PieChart>
        </ResponsiveContainer>
        <ul className="pie-legend">
          {rows.map((r, i) => (
            <li key={r.name}>
              <i style={{ background: SLICES[i % SLICES.length] }} />
              {short(r.name, 18)}
            </li>
          ))}
        </ul>
      </div>
    );
  }

  if (data.kind === "bar" || data.kind === "line" || data.kind === "area") {
    const names = data.series ? data.series.map((_, i) => `s${i}`) : ["value"];
    const titles = data.series ? data.series.map((s) => seriesLabel(t, s.name)) : [valueName];
    const rows = data.labels.map((l, i) => {
      const row: Record<string, string | number | null> = { label: String(l) };
      if (data.series) data.series.forEach((s, k) => (row[`s${k}`] = s.values[i]));
      else row.value = data.values[i];
      return row;
    });
    const many = names.length > 1;
    const color = (i: number) => (many ? SLICES[i % SLICES.length] : "var(--accent)");
    const label = (n: string) => (many ? titles[names.indexOf(n)] : valueName);
    const legend = many ? <Legend wrapperStyle={{ fontSize: 12, color: "var(--ink-soft)" }} /> : null;
    const margin = { top: 8, right: 16, bottom: 4, left: 4 };
    const common = (
      <>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="label" tick={AXIS} tickFormatter={(v) => short(v, 12)} stroke={GRID} minTickGap={24} />
        <YAxis tick={AXIS} tickFormatter={axis} stroke={GRID} width={64} />
        <Tooltip {...tip} formatter={(v, n) => [fmt(v), label(String(n))]} />
        {legend}
      </>
    );
    if (data.kind === "line")
      return (
        <div className="chart-box" style={{ height }} role="img" aria-label={valueName}>
          <ResponsiveContainer>
            <LineChart data={rows} margin={margin}>
              {common}
              {names.map((n, i) => (
                <Line key={n} type="monotone" dataKey={n} name={label(n)} stroke={color(i)} strokeWidth={2.5} dot={rows.length < 25} connectNulls isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      );
    if (data.kind === "area")
      return (
        <div className="chart-box" style={{ height }} role="img" aria-label={valueName}>
          <ResponsiveContainer>
            <AreaChart data={rows} margin={margin}>
              {common}
              {names.map((n, i) => (
                <Area key={n} type="monotone" dataKey={n} name={label(n)} stroke={color(i)} fill={color(i)} fillOpacity={0.28} strokeWidth={2} stackId={spec.stack ? "s" : undefined} connectNulls isAnimationActive={false} />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      );
    const horizontal = rows.length > 6 || rows.some((r) => String(r.label).length > 10);
    return (
      <div className="chart-box" style={{ height: horizontal ? Math.max(height, rows.length * (many && !spec.stack ? 18 * names.length : 30) + 60) : height }} role="img" aria-label={valueName}>
        <ResponsiveContainer>
          <BarChart data={rows} layout={horizontal ? "vertical" : "horizontal"} margin={margin}>
            <CartesianGrid stroke={GRID} strokeDasharray="3 3" horizontal={!horizontal} vertical={horizontal} />
            {horizontal ? (
              <>
                <XAxis type="number" tick={AXIS} tickFormatter={axis} stroke={GRID} />
                <YAxis type="category" dataKey="label" tick={AXIS} width={110} tickFormatter={(v) => short(v, 16)} stroke={GRID} interval={0} />
              </>
            ) : (
              <>
                <XAxis dataKey="label" tick={AXIS} tickFormatter={(v) => short(v, 12)} stroke={GRID} />
                <YAxis tick={AXIS} tickFormatter={axis} stroke={GRID} width={64} />
              </>
            )}
            <Tooltip {...tip} formatter={(v, n) => [fmt(v), label(String(n))]} cursor={{ fill: "var(--glass-bg)" }} />
            {legend}
            {names.map((n, i) => (
              <Bar key={n} dataKey={n} name={label(n)} fill={color(i)} stackId={spec.stack ? "s" : undefined} radius={spec.stack ? 0 : horizontal ? [0, 6, 6, 0] : [6, 6, 0, 0]} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    );
  }

  if (data.kind === "scatter") {
    const groups = data.groups?.length ? data.groups : [{ name: "", points: data.points }];
    const toRows = (pts: number[][]) => pts.map((p) => ({ x: p[0], y: p[1], z: p[2] ?? 1 }));
    return (
      <div className="chart-box" style={{ height }} role="img" aria-label={`${spec.x} / ${spec.y}`}>
        <ResponsiveContainer>
          <ScatterChart margin={{ top: 8, right: 16, bottom: 18, left: 4 }}>
            <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
            <XAxis type="number" dataKey="x" name={spec.x} tick={AXIS} tickFormatter={axis} stroke={GRID} label={{ value: spec.x, position: "insideBottom", offset: -10, fill: "var(--ink-soft)", fontSize: 12 }} />
            <YAxis type="number" dataKey="y" name={spec.y} tick={AXIS} tickFormatter={axis} stroke={GRID} width={64} />
            {data.sized && <ZAxis type="number" dataKey="z" range={[30, 400]} name={spec.size} />}
            <Tooltip {...tip} formatter={fmt} cursor={{ strokeDasharray: "3 3" }} />
            {groups.length > 1 && <Legend wrapperStyle={{ fontSize: 12, color: "var(--ink-soft)" }} />}
            {groups.map((g, i) => (
              <Scatter key={g.name || i} name={g.name} data={toRows(g.points)} fill={groups.length > 1 ? SLICES[i % SLICES.length] : "var(--accent)"} fillOpacity={0.6} isAnimationActive={false} />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
        {data.correlation !== null && <p className="chart-note">{t("data.charts.correlation", { value: fmtNumber(data.correlation, 2) })}</p>}
      </div>
    );
  }

  if (data.kind === "boxplot") return <BoxPlot boxes={data.boxes} height={height} />;

  if (data.kind === "heatmap") {
    const span = data.max - data.min || 1;
    const cell = new Map(data.cells.map(([xi, yi, v]) => [`${xi}-${yi}`, v]));
    return (
      <div className="heatmap" role="img" aria-label={`${spec.x} / ${spec.y}`} style={{ gridTemplateColumns: `minmax(70px, auto) repeat(${data.x_labels.length}, minmax(34px, 1fr))` }}>
        <span />
        {data.x_labels.map((l) => (
          <span key={l} className="hm-head" title={l}>
            {short(l, 9)}
          </span>
        ))}
        {data.y_labels.map((yl, yi) => (
          <HeatRow key={yl} label={yl} xs={data.x_labels} yi={yi} cell={cell} min={data.min} span={span} />
        ))}
      </div>
    );
  }

  if (data.kind !== "histogram") return null;
  const rows = data.bins.map((b) => ({ label: `${fmtNumber(b.from, 1)} – ${fmtNumber(b.to, 1)}`, value: b.count }));
  return (
    <div className="chart-box" style={{ height }} role="img" aria-label={spec.x}>
      <ResponsiveContainer>
        <BarChart data={rows} barCategoryGap={2} margin={{ top: 8, right: 16, bottom: 4, left: 4 }}>
          <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={AXIS} stroke={GRID} interval="preserveStartEnd" minTickGap={30} tickFormatter={(v) => short(v, 12)} />
          <YAxis tick={AXIS} stroke={GRID} width={48} allowDecimals={false} />
          <Tooltip {...tip} formatter={(v) => [fmt(v), t("data.charts.rows")]} cursor={{ fill: "var(--glass-bg)" }} />
          <Bar dataKey="value" fill="var(--accent)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function HeatRow({ label, xs, yi, cell, min, span }: { label: string; xs: string[]; yi: number; cell: Map<string, number>; min: number; span: number }) {
  return (
    <>
      <span className="hm-side" title={label}>
        {short(label, 14)}
      </span>
      {xs.map((_, xi) => {
        const v = cell.get(`${xi}-${yi}`);
        const k = v === undefined ? 0 : 0.12 + 0.88 * ((v - min) / span);
        return (
          <span key={xi} className="hm-cell" title={v === undefined ? "" : fmtNumber(v, 2)} style={{ background: v === undefined ? "transparent" : `color-mix(in srgb, var(--accent) ${Math.round(k * 100)}%, transparent)`, color: k > 0.55 ? "#fff" : "var(--ink)" }}>
            {v === undefined ? "" : axis(v)}
          </span>
        );
      })}
    </>
  );
}

function BoxPlot({ boxes, height }: { boxes: Box[]; height: number }) {
  const W = 640;
  const H = Math.max(height, 220);
  const pad = { l: 56, r: 12, t: 12, b: 44 };
  const all = boxes.flatMap((b) => [b.min, b.max, ...b.outliers]);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo || 1;
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - (v - lo) / span);
  const step = (W - pad.l - pad.r) / boxes.length;
  const bw = Math.min(54, step * 0.55);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((k) => lo + span * k);
  return (
    <div className="chart-box">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="boxplot" style={{ display: "block" }}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke={GRID} strokeDasharray="3 3" />
            <text x={pad.l - 6} y={y(v) + 4} textAnchor="end" fontSize={12} fill="var(--ink-soft)">
              {axis(v)}
            </text>
          </g>
        ))}
        {boxes.map((b, i) => {
          const cx = pad.l + step * (i + 0.5);
          return (
            <g key={b.name}>
              <title>{`${b.name} — min ${fmtNumber(b.min, 2)} · Q1 ${fmtNumber(b.q1, 2)} · médiane ${fmtNumber(b.median, 2)} · Q3 ${fmtNumber(b.q3, 2)} · max ${fmtNumber(b.max, 2)}`}</title>
              <line x1={cx} x2={cx} y1={y(b.max)} y2={y(b.min)} stroke="var(--ink-soft)" strokeWidth={1.5} />
              <line x1={cx - bw / 4} x2={cx + bw / 4} y1={y(b.max)} y2={y(b.max)} stroke="var(--ink-soft)" strokeWidth={1.5} />
              <line x1={cx - bw / 4} x2={cx + bw / 4} y1={y(b.min)} y2={y(b.min)} stroke="var(--ink-soft)" strokeWidth={1.5} />
              <rect x={cx - bw / 2} y={y(b.q3)} width={bw} height={Math.max(2, y(b.q1) - y(b.q3))} rx={6} fill="var(--accent)" fillOpacity={0.35} stroke="var(--accent)" strokeWidth={2} />
              <line x1={cx - bw / 2} x2={cx + bw / 2} y1={y(b.median)} y2={y(b.median)} stroke="var(--accent)" strokeWidth={3} />
              {b.outliers.map((o, k) => (
                <circle key={k} cx={cx} cy={y(o)} r={3} fill="none" stroke="var(--bad)" strokeWidth={1.5} />
              ))}
              <text x={cx} y={H - 22} textAnchor="middle" fontSize={12} fill="var(--ink-soft)">
                {short(b.name, 12)}
              </text>
              <text x={cx} y={H - 8} textAnchor="middle" fontSize={11} fill="var(--ink-soft)">
                {`n=${b.count}`}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
