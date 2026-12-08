import { useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import Background from "../components/Background";
import Logo from "../components/Logo";
import PrismHero from "../components/PrismHero";
import { LangToggle, ThemeToggle } from "../components/Toggles";
import { BarChart, Donut, HBars, LineChart, Scatter } from "../landing/Charts";
import CleanDemo from "../landing/CleanDemo";
import { useCountUp, useInView } from "../landing/hooks";
import "../landing/strings";
import "../landing/landing.css";

const SALES = [42, 48, 45, 58, 63, 60, 74, 82, 79, 94, 101, 112];
const MONTHS_FR = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];

const FEATURE_ICONS = [
  "M4 6h16M4 12h10M4 18h6m8-3 2 2 3-4",
  "M4 20V10m6 10V4m6 16v-7m4 7H3",
  "M8 7a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8 2a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z",
  "M12 3 3 8l9 5 9-5-9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5",
  "M12 17v.01M9.5 9a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1 1-1.1 1.8M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z",
  "M3 5h8M7 3v2m-3 8c2 0 5-3 5-8M5 9c0 3 3 5 6 5m3 7 4-10 4 10m-1.5-3h-5",
];

function Header() {
  const { t } = useTranslation();
  return (
    <header className="lp-head glass">
      <a className="brand" href="#top" aria-label="Prysma">
        <Logo size={30} />
        <span className="brand-name">Prysma</span>
      </a>
      <nav className="lp-nav" aria-label={t("landing.nav.label")}>
        <a href="#how">{t("landing.nav.how")}</a>
        <a href="#features">{t("landing.nav.features")}</a>
        <a href="#charts">{t("landing.nav.charts")}</a>
        <a href="#faq">{t("landing.nav.faq")}</a>
      </nav>
      <div className="lp-head-tools">
        <LangToggle />
        <ThemeToggle />
        <Link className="lp-login" to="/login">
          {t("landing.nav.login")}
        </Link>
        <Link className="btn-primary lp-start" to="/register">
          {t("landing.nav.start")}
        </Link>
      </div>
    </header>
  );
}

/** Aperçu de tableau de bord : indicateurs qui comptent, courbe qui se trace, pastilles flottantes. */
function HeroPreview() {
  const { t } = useTranslation();
  const { ref, seen } = useInView<HTMLDivElement>(0.2);
  const rows = useCountUp(12480, seen);
  const cols = useCountUp(14, seen, 900);
  const pct = useCountUp(97, seen, 1600);
  const fmt = new Intl.NumberFormat(t("landing.preview.example") === "Sample data" ? "en" : "fr");
  return (
    <div className="preview glass" ref={ref} role="group" aria-label={t("landing.preview.alt")}>
      <div className="preview-bar">
        <span className="dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        <span className="file">ventes_2026.csv</span>
        <span className="tag">{t("landing.preview.example")}</span>
      </div>
      <div className="kpis">
        <div>
          <strong>{fmt.format(Math.round(rows))}</strong>
          <span>{t("landing.preview.rows")}</span>
        </div>
        <div>
          <strong>{Math.round(cols)}</strong>
          <span>{t("landing.preview.cols")}</span>
        </div>
        <div>
          <strong>{Math.round(pct)} %</strong>
          <span>{t("landing.preview.complete")}</span>
        </div>
      </div>
      <p className="preview-title">{t("landing.preview.chartTitle")}</p>
      <LineChart data={SALES} labels={MONTHS_FR} label={t("landing.preview.chartTitle")} height={170} />
      <span className="chip chip-a">{t("landing.preview.dup")}</span>
      <span className="chip chip-b">{t("landing.preview.model")}</span>
    </div>
  );
}

const IMPORT_COLS = [
  { k: "date", type: "tDate", fill: 100 },
  { k: "client", type: "tText", fill: 100 },
  { k: "country", type: "tCat", fill: 92 },
  { k: "amount", type: "tNum", fill: 97 },
  { k: "qty", type: "tNum", fill: 100 },
] as const;

function ImportPanel() {
  const { t } = useTranslation();
  const { ref, seen } = useInView<HTMLUListElement>(0.3);
  return (
    <ul className={`cols ${seen ? "on" : ""}`} ref={ref}>
      {IMPORT_COLS.map((c, i) => (
        <li key={c.k} style={{ ["--i" as string]: i }}>
          <span className="col-name">{t(`landing.how.import.${c.k}`)}</span>
          <span className={`pill pill-${c.type}`}>{t(`landing.how.import.${c.type}`)}</span>
          <span className="meter">
            <span style={{ ["--w" as string]: `${c.fill}%` }} />
          </span>
          <span className="col-fill">
            {c.fill} % {t("landing.how.import.complete")}
          </span>
        </li>
      ))}
    </ul>
  );
}

function VisualizePanel() {
  const { t } = useTranslation();
  return (
    <div className="duo">
      <figure>
        <figcaption>{t("landing.how.visualize.line")}</figcaption>
        <LineChart data={SALES} labels={MONTHS_FR} label={t("landing.how.visualize.line")} />
      </figure>
      <figure>
        <figcaption>{t("landing.how.visualize.bars")}</figcaption>
        <BarChart data={[86, 64, 47, 31]} labels={["Douala", "Yaoundé", "Bafoussam", "Garoua"]} label={t("landing.how.visualize.bars")} />
      </figure>
    </div>
  );
}

function ModelPanel() {
  const { t } = useTranslation();
  const pct = (v: number) => v.toFixed(2).replace(".", t("landing.preview.example") === "Sample data" ? "." : ",");
  return (
    <div className="duo">
      <figure>
        <figcaption>{t("landing.how.model.scores")}</figcaption>
        <HBars
          rows={[
            { name: t("landing.how.model.linear"), value: 0.78 },
            { name: t("landing.how.model.forest"), value: 0.91 },
            { name: t("landing.how.model.boost"), value: 0.89 },
          ]}
          highlight={1}
          format={pct}
          label={t("landing.how.model.scores")}
        />
        <p className="best-note">{t("landing.how.model.best")} : {t("landing.how.model.forest")}</p>
      </figure>
      <figure>
        <figcaption>{t("landing.how.model.importance")}</figcaption>
        <HBars
          rows={[
            { name: t("landing.how.model.price"), value: 0.46 },
            { name: t("landing.how.model.season"), value: 0.27 },
            { name: t("landing.how.model.region"), value: 0.18 },
            { name: t("landing.how.model.promo"), value: 0.09 },
          ]}
          format={(v) => `${Math.round(v * 100)} %`}
          label={t("landing.how.model.importance")}
        />
      </figure>
    </div>
  );
}

const STEPS = ["import", "clean", "visualize", "model"] as const;

function HowItWorks() {
  const { t } = useTranslation();
  const [step, setStep] = useState<(typeof STEPS)[number]>("import");
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  function onKey(e: KeyboardEvent, i: number) {
    const next = e.key === "ArrowRight" || e.key === "ArrowDown" ? (i + 1) % 4 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? (i + 3) % 4 : -1;
    if (next < 0) return;
    e.preventDefault();
    setStep(STEPS[next]);
    tabs.current[next]?.focus();
  }

  return (
    <section id="how" className="lp-sec">
      <div className="how-intro">
        <div>
          <h2>{t("landing.how.title")}</h2>
          <p className="lead">{t("landing.how.text")}</p>
        </div>
        <PrismHero />
      </div>
      <div className="stepper glass">
        <div className="tabs" role="tablist" aria-label={t("landing.how.tabs")}>
          {STEPS.map((s, i) => (
            <button key={s} ref={(el) => { tabs.current[i] = el; }} role="tab" id={`tab-${s}`} aria-selected={step === s} aria-controls={`panel-${s}`} tabIndex={step === s ? 0 : -1} onClick={() => setStep(s)} onKeyDown={(e) => onKey(e, i)}>
              <span className="tab-n" aria-hidden="true">{i + 1}</span>
              {t(`landing.how.${s}.name`)}
            </button>
          ))}
        </div>
        <div className="panel" role="tabpanel" id={`panel-${step}`} aria-labelledby={`tab-${step}`} key={step}>
          <div className="panel-text">
            <h3>{t(`landing.how.${step}.title`)}</h3>
            <p>{t(`landing.how.${step}.text`)}</p>
            <span className="tag">{t("landing.how.example")}</span>
          </div>
          <div className="panel-visual">
            {step === "import" && <ImportPanel />}
            {step === "clean" && <CleanDemo />}
            {step === "visualize" && <VisualizePanel />}
            {step === "model" && <ModelPanel />}
          </div>
        </div>
      </div>
    </section>
  );
}

function Features() {
  const { t } = useTranslation();
  const items = t("landing.features.items", { returnObjects: true }) as { t: string; d: string }[];
  return (
    <section id="features" className="lp-sec">
      <h2>{t("landing.features.title")}</h2>
      <ul className="features">
        {items.map((f, i) => (
          <li key={f.t} className="glass feature">
            <span className="f-icon" style={{ ["--c" as string]: `var(--beam-${(i % 4) + 1})` }} aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <path d={FEATURE_ICONS[i]} />
              </svg>
            </span>
            <h3>{f.t}</h3>
            <p>{f.d}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

function ChartsShowcase() {
  const { t } = useTranslation();
  return (
    <section id="charts" className="lp-sec">
      <h2>{t("landing.charts.title")}</h2>
      <p className="lead">{t("landing.charts.text")}</p>
      <div className="showcase">
        <article className="glass shown">
          <LineChart data={[30, 36, 34, 48, 55, 52, 68, 74]} label={t("landing.charts.line.name")} />
          <h3>{t("landing.charts.line.name")}</h3>
          <p>{t("landing.charts.line.rule")}</p>
        </article>
        <article className="glass shown">
          <Donut parts={[46, 34, 20]} labels={[t("landing.charts.donut.a"), t("landing.charts.donut.b"), t("landing.charts.donut.c")]} label={t("landing.charts.donut.name")} />
          <h3>{t("landing.charts.donut.name")}</h3>
          <p>{t("landing.charts.donut.rule")}</p>
        </article>
        <article className="glass shown">
          <Scatter label={t("landing.charts.scatter.name")} />
          <h3>{t("landing.charts.scatter.name")}</h3>
          <p>{t("landing.charts.scatter.rule")}</p>
        </article>
      </div>
      <p className="example-note">{t("landing.charts.example")}</p>
    </section>
  );
}

function Audience() {
  const { t } = useTranslation();
  return (
    <section className="lp-sec">
      <h2>{t("landing.audience.title")}</h2>
      <div className="duo audience">
        {(["pros", "juniors"] as const).map((k) => (
          <article key={k} className="glass pad">
            <h3>{t(`landing.audience.${k}.t`)}</h3>
            <p>{t(`landing.audience.${k}.d`)}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

function Trust() {
  const { t } = useTranslation();
  const items = t("landing.trust.items", { returnObjects: true }) as string[];
  return (
    <section className="lp-sec">
      <div className="trust glass">
        <h2>{t("landing.trust.title")}</h2>
        <ul>
          {items.map((x) => (
            <li key={x}>
              <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d="m3.5 8.5 3 3 6-7" />
              </svg>
              {x}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Faq() {
  const { t } = useTranslation();
  const items = t("landing.faq.items", { returnObjects: true }) as { q: string; a: string }[];
  return (
    <section id="faq" className="lp-sec faq">
      <h2>{t("landing.faq.title")}</h2>
      {items.map((f) => (
        <details key={f.q} className="glass">
          <summary>{f.q}</summary>
          <p>{f.a}</p>
        </details>
      ))}
    </section>
  );
}

export default function Landing() {
  const { t } = useTranslation();
  return (
    <div className="lp" id="top">
      <Background />
      <Header />
      <main>
        <section className="lp-hero">
          <div className="hero-copy">
            <span className="badge">{t("landing.hero.badge")}</span>
            <h1>{t("landing.hero.title")}</h1>
            <p className="lead">{t("landing.hero.text")}</p>
            <div className="cta-row">
              <Link className="btn-primary" to="/register">
                {t("landing.hero.primary")}
              </Link>
              <a className="btn ghost" href="#how">
                {t("landing.hero.secondary")}
              </a>
            </div>
            <p className="note">{t("landing.hero.note")}</p>
          </div>
          <HeroPreview />
        </section>

        <p className="formats">
          <span>{t("landing.formats.title")}</span>
          <b>{t("landing.formats.csv")}</b>
          <b>{t("landing.formats.xlsx")}</b>
          <b className="soon-f">{t("landing.formats.sql")}</b>
        </p>

        <HowItWorks />
        <Features />
        <ChartsShowcase />
        <Audience />
        <Trust />
        <Faq />

        <section className="lp-sec final glass">
          <h2>{t("landing.cta.title")}</h2>
          <p className="lead">{t("landing.cta.text")}</p>
          <div className="cta-row center">
            <Link className="btn-primary" to="/register">
              {t("landing.cta.action")}
            </Link>
            <Link className="btn ghost" to="/login">
              {t("landing.cta.login")}
            </Link>
          </div>
        </section>
      </main>
      <footer className="lp-foot">{t("landing.footer")}</footer>
    </div>
  );
}
