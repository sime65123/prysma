import { useTranslation } from "react-i18next";
import type { ColumnProfile } from "./types";
import { fmtNumber } from "./util";

/** Petit histogramme en barres (une barre par intervalle). */
function Bars({ counts, label }: { counts: number[]; label: string }) {
  const max = Math.max(...counts, 1);
  return (
    <svg className="mini-bars" viewBox={`0 0 ${counts.length * 10} 40`} preserveAspectRatio="none" role="img" aria-label={label}>
      {counts.map((c, i) => {
        const h = c === 0 ? 0 : Math.max(2, (c / max) * 38);
        return <rect key={i} x={i * 10 + 1} y={40 - h} width="8" height={h} rx="2" />;
      })}
    </svg>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

export default function ColumnCard({ col, rows }: { col: ColumnProfile; rows: number }) {
  const { t } = useTranslation();
  const s = col.stats;
  const kindLabel = t(`data.dataset.kinds.${col.kind}`);
  return (
    <article className="glass col-card">
      <header>
        <h3 title={col.name}>{col.name}</h3>
        <span className={`kind kind-${col.kind}`}>{kindLabel}</span>
      </header>

      <div className="miss" role="img" aria-label={`${t("data.dataset.missing")} : ${fmtNumber(col.missing_pct, 1)} %`}>
        <span className="miss-bar">
          <span style={{ width: `${Math.min(100, col.missing_pct)}%` }} />
        </span>
        <span className="miss-txt">
          {t("data.dataset.missing")} {fmtNumber(col.missing)} ({fmtNumber(col.missing_pct, 1)} %)
        </span>
      </div>

      {col.kind === "numeric" && s?.histogram && (
        <>
          <Bars counts={s.histogram.counts} label={col.name} />
          <dl className="stats">
            <Stat label={t("data.dataset.min")} value={fmtNumber(s.min as number)} />
            <Stat label={t("data.dataset.median")} value={fmtNumber(s.median)} />
            <Stat label={t("data.dataset.mean")} value={fmtNumber(s.mean)} />
            <Stat label={t("data.dataset.max")} value={fmtNumber(s.max as number)} />
            <Stat label={t("data.dataset.std")} value={fmtNumber(s.std)} />
            <Stat label={t("data.dataset.unique")} value={fmtNumber(col.unique, 0)} />
          </dl>
        </>
      )}

      {col.kind === "datetime" && s?.histogram && (
        <>
          <Bars counts={s.histogram.counts} label={col.name} />
          <dl className="stats">
            <Stat label={t("data.dataset.min")} value={String(s.min ?? "—").slice(0, 10)} />
            <Stat label={t("data.dataset.max")} value={String(s.max ?? "—").slice(0, 10)} />
            <Stat label={t("data.dataset.span")} value={t("data.dataset.days", { count: s.span_days ?? 0 })} />
          </dl>
        </>
      )}

      {col.kind === "boolean" && s && (
        <div className="split" role="img" aria-label={`${t("data.dataset.yes")} ${s.true} / ${t("data.dataset.no")} ${s.false}`}>
          <span className="split-bar">
            <span style={{ width: `${((s.true ?? 0) / Math.max(1, (s.true ?? 0) + (s.false ?? 0))) * 100}%` }} />
          </span>
          <span className="split-txt">
            {t("data.dataset.yes")} {fmtNumber(s.true, 0)} · {t("data.dataset.no")} {fmtNumber(s.false, 0)}
          </span>
        </div>
      )}

      {(col.kind === "categorical" || col.kind === "text") && (
        <>
          <ul className="top">
            {(col.top ?? []).slice(0, col.kind === "categorical" ? 5 : 3).map((v) => (
              <li key={v.value}>
                <span className="top-name" title={v.value}>
                  {v.value}
                </span>
                <span className="top-bar">
                  <span style={{ width: `${(v.count / Math.max(1, rows - col.missing)) * 100}%` }} />
                </span>
                <span className="top-n">{fmtNumber(v.count, 0)}</span>
              </li>
            ))}
          </ul>
          <p className="muted">
            {t("data.dataset.unique")} : {fmtNumber(col.unique, 0)}
          </p>
        </>
      )}

      {col.warnings.length > 0 && (
        <ul className="warns">
          {col.warnings.map((w) => {
            const txt = t(`data.dataset.warn.${w}`, { returnObjects: true, defaultValue: [w, ""] }) as string[];
            return (
              <li key={w}>
                <strong>{txt[0]}</strong>
                {txt[1] && <span>{txt[1]}</span>}
              </li>
            );
          })}
        </ul>
      )}
    </article>
  );
}
