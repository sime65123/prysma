import { useTranslation } from "react-i18next";
import ApiStatus from "../components/ApiStatus";
import PrismHero from "../components/PrismHero";
import Roadmap from "../components/Roadmap";

const STEPS = ["import", "clean", "visualize", "model"] as const;

/** Accueil. Ses blocs sont des enfants directs de la grille `.main` (voir Shell). */
export default function Home() {
  const { t } = useTranslation();
  return (
    <>
      <section className="hero glass">
        <div className="hero-copy">
          <h1>{t("hero.title")}</h1>
          <p>{t("hero.text")}</p>
        </div>
        <PrismHero />
      </section>

      <section aria-labelledby="steps-title" className="steps-wrap">
        <h2 id="steps-title" className="section-title">
          {t("steps.title")}
        </h2>
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s} className={`step step-${i + 1}`}>
              <h3>{t(`steps.${s}.name`)}</h3>
              <p>{t(`steps.${s}.text`)}</p>
            </li>
          ))}
        </ol>
      </section>

      <Roadmap />
      <ApiStatus />

      <p className="footnote">{t("footer")}</p>
    </>
  );
}
