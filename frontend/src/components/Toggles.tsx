import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { LANGS, type Lang } from "../i18n";
import Segmented from "./Segmented";

type Theme = "auto" | "light" | "dark";
const THEMES: Theme[] = ["auto", "light", "dark"];

const ICONS: Record<Theme, string> = {
  auto: "M12 3a9 9 0 1 0 0 18V3Z",
  light: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-6v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4",
  dark: "M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5Z",
};

function readTheme(): Theme {
  try {
    const t = localStorage.getItem("prysma-theme");
    if (t === "light" || t === "dark") return t;
  } catch {
    /* stockage indisponible : thème automatique */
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

  return (
    <Segmented<Theme>
      label={t("theme.label")}
      value={theme}
      onChange={setTheme}
      options={THEMES.map((v) => ({
        value: v,
        label: t(`theme.${v}`),
        content: (
          <svg viewBox="0 0 24 24" className="seg-icon" aria-hidden="true" focusable="false">
            <path d={ICONS[v]} />
          </svg>
        ),
      }))}
    />
  );
}

export function LangToggle() {
  const { t, i18n } = useTranslation();
  return (
    <Segmented<Lang>
      label={t("lang.label")}
      value={i18n.language as Lang}
      onChange={(l) => void i18n.changeLanguage(l)}
      options={LANGS.map((l) => ({ value: l, label: l === "fr" ? "Français" : "English", content: l.toUpperCase() }))}
    />
  );
}
