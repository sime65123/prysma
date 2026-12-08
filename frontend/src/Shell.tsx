import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useMatch } from "react-router-dom";
import "./data/strings";
import "./data/data.css";
import { MobileAccount, SidebarAccount } from "./components/Account";
import Background from "./components/Background";
import Logo from "./components/Logo";
import { LangToggle, ThemeToggle } from "./components/Toggles";

type NavItem = { key: "home" | "data" | "charts" | "models"; icon: string; to?: string; end?: boolean };

const NAV: NavItem[] = [
  { key: "home", icon: "M3 11 12 4l9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z", to: "/app", end: true },
  { key: "data", icon: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Zm0 0v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6", to: "/app/projects" },
  { key: "charts", icon: "M4 20V10m6 10V4m6 16v-7m4 7H3" },
  { key: "models", icon: "M12 3 3 8l9 5 9-5-9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5" },
];

function readCollapsed(): boolean {
  try {
    return localStorage.getItem("prysma-sidebar") === "collapsed";
  } catch {
    return false;
  }
}

/** Cadre de l'application connectée : menu latéral, barre du haut mobile, onglets mobiles. */
export default function Shell() {
  const { t } = useTranslation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const isHome = Boolean(useMatch({ path: "/app", end: true }));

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
            {NAV.map((item) => {
              const inner = (
                <>
                  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                    <path d={item.icon} />
                  </svg>
                  <span className="nav-text">{t(`nav.${item.key}`)}</span>
                  {!item.to && <span className="soon">{t("nav.soon")}</span>}
                </>
              );
              return item.to ? (
                <NavLink key={item.key} to={item.to} end={item.end} className="nav-item" title={t(`nav.${item.key}`)}>
                  {inner}
                </NavLink>
              ) : (
                <button key={item.key} type="button" className="nav-item" title={t(`nav.${item.key}`)} aria-disabled="true" onClick={(e) => e.preventDefault()}>
                  {inner}
                </button>
              );
            })}
          </nav>

          <div className="sidebar-foot">
            <LangToggle />
            <ThemeToggle />
            <SidebarAccount />
          </div>
        </aside>

        <main className={isHome ? "main" : "main main-plain"}>
          <header className="mobilebar glass">
            <div className="brand">
              <Logo size={28} />
              <span className="brand-name">Prysma</span>
            </div>
            <div className="mobilebar-tools">
              <LangToggle />
              <MobileAccount />
            </div>
          </header>

          <Outlet />
        </main>

        <nav aria-label={t("nav.label")} className="glass tabbar">
          {NAV.map((item) => {
            const inner = (
              <>
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d={item.icon} />
                </svg>
                <span>{t(`nav.${item.key}`)}</span>
              </>
            );
            return item.to ? (
              <NavLink key={item.key} to={item.to} end={item.end} className="tab">
                {inner}
              </NavLink>
            ) : (
              <button key={item.key} type="button" className="tab" aria-disabled="true">
                {inner}
              </button>
            );
          })}
        </nav>
      </div>
    </>
  );
}
