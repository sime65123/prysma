import { useTranslation } from "react-i18next";

type State = "done" | "current" | "next";
const PHASES: { key: string; state: State }[] = [
  { key: "p0", state: "done" },
  { key: "p1", state: "current" },
  { key: "p2", state: "next" },
  { key: "p3", state: "next" },
  { key: "p4", state: "next" },
  { key: "p5", state: "next" },
  { key: "p6", state: "next" },
];

/** Avancement des phases de la V1 (reflète la feuille de route du cahier des charges). */
export default function Roadmap() {
  const { t } = useTranslation();
  return (
    <section className="glass roadmap" aria-labelledby="road-title">
      <h2 id="road-title" className="section-title">
        {t("roadmap.title")}
      </h2>
      <p className="road-text">{t("roadmap.text")}</p>
      <ol className="phases">
        {PHASES.map((p) => (
          <li key={p.key} className={`phase phase-${p.state}`} aria-current={p.state === "current" ? "step" : undefined}>
            <span className="phase-dot" aria-hidden="true" />
            <span className="phase-name">{t(`roadmap.phases.${p.key}`)}</span>
            <span className="phase-state">{t(`roadmap.state.${p.state}`)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
