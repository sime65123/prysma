import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { reducedMotion, useInView } from "./hooks";

type Row = { id: number; name: string; country: string; fixedCountry: string; amount: number | null };
const ROWS: Row[] = [
  { id: 1, name: "Amina", country: "Cameroun", fixedCountry: "Cameroun", amount: 120 },
  { id: 2, name: "Joseph", country: "cameroun", fixedCountry: "Cameroun", amount: null },
  { id: 3, name: "Amina", country: "Cameroun", fixedCountry: "Cameroun", amount: 120 },
  { id: 4, name: "Léa", country: "CMR", fixedCountry: "Cameroun", amount: 85 },
  { id: 5, name: "Paul", country: "Cameroon", fixedCountry: "Cameroun", amount: 95 },
];

/** Montre trois corrections appliquées une à une : valeur manquante, doublon, orthographe. */
export default function CleanDemo() {
  const { t } = useTranslation();
  const { ref, seen } = useInView<HTMLDivElement>(0.4);
  const [phase, setPhase] = useState(0);
  const timers = useRef<number[]>([]);

  const play = useCallback(() => {
    timers.current.forEach(clearTimeout);
    if (reducedMotion()) {
      setPhase(3);
      return;
    }
    setPhase(0);
    timers.current = [1, 2, 3].map((p) => window.setTimeout(() => setPhase(p), 900 + (p - 1) * 1300));
  }, []);

  useEffect(() => {
    if (seen) play();
    return () => timers.current.forEach(clearTimeout);
  }, [seen, play]);

  const fixes = [t("landing.how.clean.fix1"), t("landing.how.clean.fix2"), t("landing.how.clean.fix3")];
  return (
    <div className="clean" ref={ref}>
      <div className="tablewrap">
        <table className="demo-table">
          <thead>
            <tr>
              <th>{t("landing.how.clean.client")}</th>
              <th>{t("landing.how.clean.country")}</th>
              <th className="num">{t("landing.how.clean.amount")}</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map((r) => {
              const removed = r.id === 3 && phase >= 2;
              const dupWarn = r.id === 3 && phase === 1;
              return (
                <tr key={r.id} className={removed ? "gone" : ""} data-warn={dupWarn || undefined}>
                  <td>{r.name}</td>
                  <td className={r.country !== r.fixedCountry ? (phase >= 3 ? "fixed" : "bad") : ""}>{phase >= 3 ? r.fixedCountry : r.country}</td>
                  <td className={`num ${r.amount === null ? (phase >= 1 ? "fixed" : "bad") : ""}`}>{r.amount === null ? (phase >= 1 ? "95" : "—") : r.amount}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="fixes" aria-live="polite">
        {fixes.map((f, i) => (
          <li key={f} className={phase > i ? "done" : ""}>
            <span className="tick" aria-hidden="true">
              <svg viewBox="0 0 16 16">
                <path d="m3.5 8.5 3 3 6-7" />
              </svg>
            </span>
            {f}
          </li>
        ))}
      </ul>
      <button type="button" className="btn replay" onClick={play}>
        {t("landing.how.clean.replay")}
      </button>
    </div>
  );
}
