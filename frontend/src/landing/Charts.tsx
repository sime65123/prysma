import { useId } from "react";
import { useInView } from "./hooks";

/** Graphiques en SVG pur. Chacun s'anime une fois, quand il entre dans l'écran (voir landing.css). */

type Pt = [number, number];

/** Courbe lissée passant par les points. */
function smooth(p: Pt[]): string {
  let d = `M${p[0][0]} ${p[0][1]}`;
  for (let i = 1; i < p.length; i++) {
    const [x0, y0] = p[i - 1];
    const [x1, y1] = p[i];
    const mx = (x0 + x1) / 2;
    d += ` C${mx} ${y0} ${mx} ${y1} ${x1} ${y1}`;
  }
  return d;
}

export function LineChart({ data, labels, label, height = 180 }: { data: number[]; labels?: string[]; label: string; height?: number }) {
  const { ref, seen } = useInView<SVGSVGElement>();
  const id = useId();
  const W = 400;
  const H = height;
  const pad = { l: 8, r: 8, t: 14, b: labels ? 24 : 8 };
  const min = Math.min(...data) * 0.9;
  const max = Math.max(...data) * 1.05;
  const pts: Pt[] = data.map((v, i) => [pad.l + (i * (W - pad.l - pad.r)) / (data.length - 1), pad.t + (1 - (v - min) / (max - min)) * (H - pad.t - pad.b)]);
  const line = smooth(pts);
  const last = pts[pts.length - 1];
  return (
    <svg ref={ref} className={`chart ${seen ? "on" : ""}`} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      <defs>
        <linearGradient id={`${id}-a`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--beam-1)" stopOpacity="0.38" />
          <stop offset="1" stopColor="var(--beam-1)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={`${id}-l`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="var(--beam-1)" />
          <stop offset="1" stopColor="var(--beam-2)" />
        </linearGradient>
      </defs>
      {[0.25, 0.5, 0.75].map((g) => (
        <line key={g} className="grid" x1={pad.l} x2={W - pad.r} y1={pad.t + g * (H - pad.t - pad.b)} y2={pad.t + g * (H - pad.t - pad.b)} />
      ))}
      <path className="c-area" d={`${line} L${last[0]} ${H - pad.b} L${pts[0][0]} ${H - pad.b}Z`} fill={`url(#${id}-a)`} />
      <path className="c-line" d={line} pathLength={1} stroke={`url(#${id}-l)`} />
      <circle className="c-dot" cx={last[0]} cy={last[1]} r="5" />
      {labels?.map((l, i) => (
        <text key={l + i} className="axis" x={pts[i][0]} y={H - 6} textAnchor="middle">
          {l}
        </text>
      ))}
    </svg>
  );
}

export function BarChart({ data, labels, label, height = 180 }: { data: number[]; labels: string[]; label: string; height?: number }) {
  const { ref, seen } = useInView<SVGSVGElement>();
  const W = 400;
  const H = height;
  const pad = { t: 16, b: 26 };
  const max = Math.max(...data);
  const slot = W / data.length;
  const bw = slot * 0.56;
  const colors = ["var(--beam-1)", "var(--beam-2)", "var(--beam-3)", "var(--beam-4)"];
  return (
    <svg ref={ref} className={`chart ${seen ? "on" : ""}`} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {[0.33, 0.66].map((g) => (
        <line key={g} className="grid" x1="0" x2={W} y1={pad.t + g * (H - pad.t - pad.b)} y2={pad.t + g * (H - pad.t - pad.b)} />
      ))}
      {data.map((v, i) => {
        const h = (v / max) * (H - pad.t - pad.b);
        return (
          <g key={labels[i]}>
            <rect className="c-bar" style={{ ["--i" as string]: i, fill: colors[i % 4] }} x={i * slot + (slot - bw) / 2} y={H - pad.b - h} width={bw} height={h} rx="8" />
            <text className="axis" x={i * slot + slot / 2} y={H - 8} textAnchor="middle">
              {labels[i]}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function Donut({ parts, labels, label }: { parts: number[]; labels: string[]; label: string }) {
  const { ref, seen } = useInView<SVGSVGElement>();
  const total = parts.reduce((a, b) => a + b, 0);
  const colors = ["var(--beam-1)", "var(--beam-2)", "var(--beam-3)"];
  let acc = 0;
  return (
    <div className="donut-wrap">
      <svg ref={ref} className={`chart donut ${seen ? "on" : ""}`} viewBox="0 0 120 120" role="img" aria-label={label}>
        <g transform="rotate(-90 60 60)">
          {parts.map((p, i) => {
            const share = (p / total) * 100;
            const offset = -acc;
            acc += share;
            return <circle key={labels[i]} className="c-arc" style={{ ["--i" as string]: i, stroke: colors[i] }} cx="60" cy="60" r="42" pathLength={100} strokeDasharray={`${Math.max(0, share - 1.2)} ${100 - Math.max(0, share - 1.2)}`} strokeDashoffset={offset} />;
          })}
        </g>
        <text className="donut-num" x="60" y="66" textAnchor="middle">
          {Math.round((parts[0] / total) * 100)}%
        </text>
      </svg>
      <ul className="legend">
        {labels.map((l, i) => (
          <li key={l}>
            <span className="swatch" style={{ background: colors[i] }} />
            {l}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Nuage de points déterministe + droite des moindres carrés calculée sur ces points. */
const SCATTER: Pt[] = Array.from({ length: 26 }, (_, i) => {
  const x = (i + 1) / 27;
  const noise = Math.sin(i * 12.9898) * 43758.5453;
  const n = (noise - Math.floor(noise) - 0.5) * 0.26;
  return [x, Math.min(0.97, Math.max(0.03, 0.12 + 0.76 * x + n))] as Pt;
});

export function Scatter({ label }: { label: string }) {
  const { ref, seen } = useInView<SVGSVGElement>();
  const W = 400;
  const H = 180;
  const n = SCATTER.length;
  const mx = SCATTER.reduce((a, p) => a + p[0], 0) / n;
  const my = SCATTER.reduce((a, p) => a + p[1], 0) / n;
  const slope = SCATTER.reduce((a, p) => a + (p[0] - mx) * (p[1] - my), 0) / SCATTER.reduce((a, p) => a + (p[0] - mx) ** 2, 0);
  const b = my - slope * mx;
  const X = (x: number) => 14 + x * (W - 28);
  const Y = (y: number) => H - 14 - y * (H - 28);
  return (
    <svg ref={ref} className={`chart ${seen ? "on" : ""}`} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {[0.25, 0.5, 0.75].map((g) => (
        <line key={g} className="grid" x1="14" x2={W - 14} y1={Y(g)} y2={Y(g)} />
      ))}
      {SCATTER.map(([x, y], i) => (
        <circle key={i} className="c-pt" style={{ ["--i" as string]: i }} cx={X(x)} cy={Y(y)} r="5" />
      ))}
      <line className="c-trend" x1={X(0.02)} y1={Y(b + slope * 0.02)} x2={X(0.98)} y2={Y(b + slope * 0.98)} pathLength={1} />
    </svg>
  );
}

/** Barres horizontales étiquetées (scores de modèles, importance des variables). */
export function HBars({ rows, label, highlight, format }: { rows: { name: string; value: number }[]; label: string; highlight?: number; format: (v: number) => string }) {
  const { ref, seen } = useInView<HTMLDivElement>();
  return (
    <div ref={ref} className={`hbars ${seen ? "on" : ""}`} role="img" aria-label={label}>
      {rows.map((r, i) => (
        <div key={r.name} className={`hbar ${highlight === i ? "best" : ""}`}>
          <span className="hbar-name">{r.name}</span>
          <span className="hbar-track">
            <span className="hbar-fill" style={{ ["--w" as string]: `${r.value * 100}%`, ["--i" as string]: i }} />
          </span>
          <span className="hbar-val">{format(r.value)}</span>
        </div>
      ))}
    </div>
  );
}
