import i18n from "i18next";
import { initReactI18next } from "react-i18next";

export const LANGS = ["fr", "en"] as const;
export type Lang = (typeof LANGS)[number];

const resources = {
  fr: {
    translation: {
      nav: { home: "Accueil", data: "Données", charts: "Graphiques", models: "Modèles", soon: "Bientôt", label: "Navigation principale" },
      hero: {
        title: "Vos données, nettoyées, tracées et modélisées.",
        text: "Importez un fichier, fixez quelques règles. Prysma fait le travail répétitif et vous explique chaque choix.",
        beamsLabel: "Un rayon traverse un prisme et se sépare en quatre faisceaux : importer, nettoyer, visualiser, modéliser.",
      },
      steps: {
        title: "Ce que Prysma fera pour vous",
        import: { name: "Importer", text: "CSV et Excel, avec détection automatique des colonnes." },
        clean: { name: "Nettoyer", text: "Valeurs manquantes, doublons, aberrations : vous validez les corrections proposées." },
        visualize: { name: "Visualiser", text: "Les graphiques adaptés à vos colonnes, réglables axe par axe." },
        model: { name: "Modéliser", text: "Régression ou classification, comparées automatiquement." },
      },
      api: {
        title: "Connexion à l'API",
        loading: "Vérification en cours…",
        ok: "L'API répond.",
        error: "L'API ne répond pas. Lancez le back-end avec « python manage.py runserver » dans le dossier backend, puis actualisez.",
        retry: "Vérifier à nouveau",
      },
      theme: { label: "Thème", light: "Clair", dark: "Sombre", auto: "Automatique" },
      lang: { label: "Langue" },
      sidebar: { collapse: "Réduire le menu", expand: "Agrandir le menu" },
      roadmap: {
        title: "Où en est Prysma",
        text: "La première version se construit en sept phases.",
        state: { done: "Terminée", current: "En cours", next: "À venir" },
        phases: {
          p0: "Cadrage et cahier des charges",
          p1: "Fondations : comptes, design, langues",
          p2: "Import et profilage",
          p3: "Nettoyage et jointures",
          p4: "Graphiques automatiques",
          p5: "AutoML et prédictions",
          p6: "Finitions et mise en ligne de test",
        },
      },
      footer: "Version de développement. Les fonctions arrivent phase par phase.",
    },
  },
  en: {
    translation: {
      nav: { home: "Home", data: "Data", charts: "Charts", models: "Models", soon: "Soon", label: "Main navigation" },
      hero: {
        title: "Your data, cleaned, charted and modeled.",
        text: "Import a file and set a few rules. Prysma does the repetitive work and explains every choice.",
        beamsLabel: "A beam of light passes through a prism and splits into four beams: import, clean, visualize, model.",
      },
      steps: {
        title: "What Prysma will do for you",
        import: { name: "Import", text: "CSV and Excel, with automatic column detection." },
        clean: { name: "Clean", text: "Missing values, duplicates, outliers: you approve the suggested fixes." },
        visualize: { name: "Visualize", text: "Charts suited to your columns, adjustable axis by axis." },
        model: { name: "Model", text: "Regression or classification, compared automatically." },
      },
      api: {
        title: "API connection",
        loading: "Checking…",
        ok: "The API is responding.",
        error: "The API is not responding. Start the backend with “python manage.py runserver” in the backend folder, then refresh.",
        retry: "Check again",
      },
      theme: { label: "Theme", light: "Light", dark: "Dark", auto: "Automatic" },
      lang: { label: "Language" },
      sidebar: { collapse: "Collapse menu", expand: "Expand menu" },
      roadmap: {
        title: "Where Prysma stands",
        text: "The first version is built in seven phases.",
        state: { done: "Done", current: "In progress", next: "Upcoming" },
        phases: {
          p0: "Scoping and requirements",
          p1: "Foundations: accounts, design, languages",
          p2: "Import and profiling",
          p3: "Cleaning and joins",
          p4: "Automatic charts",
          p5: "AutoML and predictions",
          p6: "Polish and test release",
        },
      },
      footer: "Development build. Features arrive phase by phase.",
    },
  },
};

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem("prysma-lang");
    if (saved === "fr" || saved === "en") return saved;
  } catch {
    /* stockage indisponible : on retombe sur la langue du navigateur */
  }
  return navigator.language.toLowerCase().startsWith("fr") ? "fr" : "en";
}

i18n.use(initReactI18next).init({
  resources,
  lng: initialLang(),
  fallbackLng: "fr",
  interpolation: { escapeValue: false },
});

let swap = false;
i18n.on("languageChanged", (lng) => {
  document.documentElement.lang = lng;
  swap = !swap;
  // Deux noms d'animation alternés (a / b) relancent l'effet à chaque changement.
  document.documentElement.dataset.swap = swap ? "a" : "b";
  try {
    localStorage.setItem("prysma-lang", lng);
  } catch {
    /* ignoré */
  }
});
document.documentElement.lang = i18n.language;

export default i18n;
