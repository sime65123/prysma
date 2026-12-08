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
      auth: {
        loginTitle: "Content de vous revoir",
        loginText: "Connectez-vous pour retrouver vos projets.",
        registerTitle: "Créer votre compte",
        registerText: "Quelques secondes suffisent. Aucune carte bancaire demandée.",
        name: "Nom affiché (facultatif)",
        email: "Adresse e-mail",
        password: "Mot de passe",
        passwordHint: "8 caractères minimum, pas trop courant.",
        show: "Afficher le mot de passe",
        hide: "Masquer le mot de passe",
        loginAction: "Se connecter",
        registerAction: "Créer mon compte",
        working: "Un instant…",
        noAccount: "Pas encore de compte ?",
        haveAccount: "Déjà un compte ?",
        toRegister: "Créer un compte",
        toLogin: "Se connecter",
        logout: "Se déconnecter",
        account: "Mon compte",
        loading: "Chargement de votre session…",
        or: "ou",
        back: "Retour à l'accueil",
        errors: {
          unique: "Un compte existe déjà avec cette adresse e-mail.",
          invalid: "Vérifiez ce champ.",
          required: "Ce champ est obligatoire.",
          blank: "Ce champ est obligatoire.",
          email: { invalid: "Cette adresse e-mail n'est pas valide." },
          password_too_short: "Le mot de passe est trop court (8 caractères minimum).",
          password_too_common: "Ce mot de passe est trop courant.",
          password_entirely_numeric: "Le mot de passe ne peut pas contenir uniquement des chiffres.",
          password_too_similar: "Le mot de passe ressemble trop à votre adresse e-mail.",
          invalid_credentials: "E-mail ou mot de passe incorrect.",
          throttled: "Trop de tentatives. Patientez une minute avant de réessayer.",
          network: "Impossible de joindre le serveur. Vérifiez que le back-end est lancé, puis réessayez.",
          unknown: "Une erreur est survenue. Réessayez.",
          invalid_code_one: "Code incorrect. Il vous reste {{count}} essai.",
          invalid_code_other: "Code incorrect. Il vous reste {{count}} essais.",
          code_expired: "Ce code a expiré. Demandez-en un nouveau.",
          too_many_attempts: "Trop d'essais. Recommencez l'inscription.",
          no_pending: "Cette inscription n'est plus en cours. Recommencez-la.",
          too_soon: "Patientez un instant avant de demander un nouveau code.",
          email_send_limit: "Trop de codes envoyés à cette adresse. Réessayez dans {{minutes}} min.",
          email_send_failed: "L'e-mail n'a pas pu être envoyé. Réessayez dans un instant.",
          google_invalid: "La connexion Google a échoué. Réessayez ou utilisez votre e-mail.",
          google_unavailable: "La connexion Google n'est pas encore activée.",
          account_disabled: "Ce compte est désactivé.",
        },
      },
      verify: {
        title: "Vérifiez votre e-mail",
        text: "Nous avons envoyé un code à 6 chiffres à",
        label: "Code de vérification",
        hint: "Le code est valable 10 minutes. Pensez aux courriers indésirables.",
        action: "Vérifier",
        resend: "Renvoyer le code",
        resendIn_one: "Renvoyer le code dans {{count}} seconde",
        resendIn_other: "Renvoyer le code dans {{count}} secondes",
        sent: "Un nouveau code vient d'être envoyé.",
        wrongEmail: "Mauvaise adresse ?",
        restart: "Recommencer l'inscription",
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
      auth: {
        loginTitle: "Welcome back",
        loginText: "Sign in to pick up your projects.",
        registerTitle: "Create your account",
        registerText: "It takes a few seconds. No credit card needed.",
        name: "Display name (optional)",
        email: "Email address",
        password: "Password",
        passwordHint: "At least 8 characters, nothing too common.",
        show: "Show password",
        hide: "Hide password",
        loginAction: "Sign in",
        registerAction: "Create my account",
        working: "One moment…",
        noAccount: "No account yet?",
        haveAccount: "Already have an account?",
        toRegister: "Create an account",
        toLogin: "Sign in",
        logout: "Sign out",
        account: "My account",
        loading: "Loading your session…",
        or: "or",
        back: "Back to home",
        errors: {
          unique: "An account already exists with this email address.",
          invalid: "Check this field.",
          required: "This field is required.",
          blank: "This field is required.",
          email: { invalid: "This email address is not valid." },
          password_too_short: "The password is too short (8 characters minimum).",
          password_too_common: "This password is too common.",
          password_entirely_numeric: "The password cannot be made of digits only.",
          password_too_similar: "The password is too similar to your email address.",
          invalid_credentials: "Incorrect email or password.",
          throttled: "Too many attempts. Wait a minute before trying again.",
          network: "Cannot reach the server. Check that the backend is running, then try again.",
          unknown: "Something went wrong. Please try again.",
          invalid_code_one: "Wrong code. {{count}} attempt left.",
          invalid_code_other: "Wrong code. {{count}} attempts left.",
          code_expired: "This code has expired. Request a new one.",
          too_many_attempts: "Too many attempts. Start the sign-up again.",
          no_pending: "This sign-up is no longer in progress. Start it again.",
          too_soon: "Wait a moment before requesting a new code.",
          email_send_limit: "Too many codes sent to this address. Try again in {{minutes}} min.",
          email_send_failed: "The email could not be sent. Try again in a moment.",
          google_invalid: "Google sign-in failed. Try again or use your email.",
          google_unavailable: "Google sign-in is not enabled yet.",
          account_disabled: "This account is disabled.",
        },
      },
      verify: {
        title: "Check your email",
        text: "We sent a 6-digit code to",
        label: "Verification code",
        hint: "The code is valid for 10 minutes. Check your spam folder.",
        action: "Verify",
        resend: "Resend the code",
        resendIn_one: "Resend the code in {{count}} second",
        resendIn_other: "Resend the code in {{count}} seconds",
        sent: "A new code has just been sent.",
        wrongEmail: "Wrong address?",
        restart: "Start the sign-up again",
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
