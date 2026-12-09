import { useTranslation } from "react-i18next";
import i18n from "../i18n";
import { Area, AreaChart, Bar, BarChart, Legend, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartData } from "./types";
import { fmtNumber, type ChartSpec } from "./util";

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
    const names = data.series ? data.series.map((s) => s.name) : ["value"];
    const rows = data.labels.map((l, i) => {
      const row: Record<string, string | number | null> = { label: String(l) };
      if (data.series) data.series.forEach((s) => (row[s.name] = s.values[i]));
      else row.value = data.values[i];
      return row;
    });
    const many = names.length > 1;
    const color = (i: number) => (many ? SLICES[i % SLICES.length] : "var(--accent)");
    const label = (n: string) => (many ? n : valueName);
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
    const rows = data.points.map(([x, y]) => ({ x, y }));
    return (
      <div className="chart-box" style={{ height }} role="img" aria-label={`${spec.x} / ${spec.y}`}>
        <ResponsiveContainer>
          <ScatterChart margin={{ top: 8, right: 16, bottom: 18, left: 4 }}>
            <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
            <XAxis type="number" dataKey="x" name={spec.x} tick={AXIS} tickFormatter={axis} stroke={GRID} label={{ value: spec.x, position: "insideBottom", offset: -10, fill: "var(--ink-soft)", fontSize: 12 }} />
            <YAxis type="number" dataKey="y" name={spec.y} tick={AXIS} tickFormatter={axis} stroke={GRID} width={64} />
            <Tooltip {...tip} formatter={fmt} cursor={{ strokeDasharray: "3 3" }} />
            <Scatter data={rows} fill="var(--accent)" fillOpacity={0.6} isAnimationActive={false} />
          </ScatterChart>
        </ResponsiveContainer>
        {data.correlation !== null && <p className="chart-note">{t("data.charts.correlation", { value: fmtNumber(data.correlation, 2) })}</p>}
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
