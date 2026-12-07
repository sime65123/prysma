import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import ApiStatus from "./components/ApiStatus";
import Background from "./components/Background";
import Logo from "./components/Logo";
import PrismHero from "./components/PrismHero";
import Roadmap from "./components/Roadmap";
import { LangToggle, ThemeToggle } from "./components/Toggles";

type NavItem = { key: "home" | "data" | "charts" | "models"; icon: string; active?: boolean };

const NAV: NavItem[] = [
  { key: "home", icon: "M3 11 12 4l9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z", active: true },
  { key: "data", icon: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Zm0 0v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" },
  { key: "charts", icon: "M4 20V10m6 10V4m6 16v-7m4 7H3" },
  { key: "models", icon: "M12 3 3 8l9 5 9-5-9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5" },
];

const STEPS = ["import", "clean", "visualize", "model"] as const;

function readCollapsed(): boolean {
  try {
    return localStorage.getItem("prysma-sidebar") === "collapsed";
  } catch {
    return false;
  }
}

export default function App() {
  const { t } = useTranslation();
  const [collapsed, setCollapsed] = useState(readCollapsed);

  useEffect(() => {
    try {
      localStorage.setItem("prysma-sidebar", collapsed ? "collapsed" : "expanded");
    } catch {
      /* ignoré */
    }
  }, [collapsed]);

  return (
    <>
      <Background />
      <div className="shell" data-collapsed={collapsed}>
        <aside className="glass sidebar">
          <div className="side-head">
            <div className="brand">
              <Logo size={34} />
              <span className="brand-name">Prysma</span>
            </div>
            <button
              type="button"
              className="collapse-btn"
              onClick={() => setCollapsed((c) => !c)}
              aria-expanded={!collapsed}
              aria-label={collapsed ? t("sidebar.expand") : t("sidebar.collapse")}
              title={collapsed ? t("sidebar.expand") : t("sidebar.collapse")}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                <rect x="3" y="4" width="18" height="16" rx="4" />
                <path d="M9 4v16" />
                <path className="chev" d="m15.5 9-3 3 3 3" />
              </svg>
            </button>
          </div>

          <nav aria-label={t("nav.label")} className="nav">
            {NAV.map((item) => (
              <button
                key={item.key}
                type="button"
                className="nav-item"
                title={t(`nav.${item.key}`)}
                aria-current={item.active ? "page" : undefined}
                aria-disabled={item.active ? undefined : true}
                onClick={(e) => !item.active && e.preventDefault()}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d={item.icon} />
                </svg>
                <span className="nav-text">{t(`nav.${item.key}`)}</span>
                {!item.active && <span className="soon">{t("nav.soon")}</span>}
              </button>
            ))}
          </nav>

          <div className="sidebar-foot">
            <LangToggle />
            <ThemeToggle />
          </div>
        </aside>

        <main className="main">
          <header className="mobilebar glass">
            <div className="brand">
              <Logo size={28} />
              <span className="brand-name">Prysma</span>
            </div>
            <div className="mobilebar-tools">
              <LangToggle />
              <ThemeToggle />
            </div>
          </header>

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
        </main>

        <nav aria-label={t("nav.label")} className="glass tabbar">
          {NAV.map((item) => (
            <button
              key={item.key}
              type="button"
              className="tab"
              aria-current={item.active ? "page" : undefined}
              aria-disabled={item.active ? undefined : true}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                <path d={item.icon} />
              </svg>
              <span>{t(`nav.${item.key}`)}</span>
            </button>
          ))}
        </nav>
      </div>
    </>
  );
}
