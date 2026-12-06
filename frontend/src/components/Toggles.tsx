import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { LANGS, type Lang } from "../i18n";

type Theme = "auto" | "light" | "dark";
const THEMES: Theme[] = ["auto", "light", "dark"];

function readTheme(): Theme {
  try {
    const t = localStorage.getItem("prysma-theme");
    if (t === "light" || t === "dark") return t;
  } catch {
    /* ignoré */
  }
  return "auto";
}

export function ThemeToggle() {
  const { t } = useTranslation();
  const [theme, setTheme] = useState<Theme>(readTheme);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "auto") delete root.dataset.theme;
    else root.dataset.theme = theme;
    try {
      if (theme === "auto") localStorage.removeItem("prysma-theme");
      else localStorage.setItem("prysma-theme", theme);
    } catch {
      /* ignoré */
    }
  }, [theme]);

  const next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
  return (
    <button
      type="button"
      className="pill"
      onClick={() => setTheme(next)}
      aria-label={`${t("theme.label")} : ${t(`theme.${theme}`)}`}
      title={t("theme.label")}
    >
      {t(`theme.${theme}`)}
    </button>
  );
}

export function LangToggle() {
  const { t, i18n } = useTranslation();
  const current = i18n.language as Lang;
  return (
    <div className="seg" role="group" aria-label={t("lang.label")}>
      {LANGS.map((l) => (
        <button key={l} type="button" aria-pressed={current === l} onClick={() => void i18n.changeLanguage(l)}>
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
