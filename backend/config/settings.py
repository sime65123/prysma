"""Réglages Django de Prysma.

Toute la configuration sensible vient des variables d'environnement
(voir `.env.example`). Rien de secret n'est écrit dans le code.
"""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY doit être défini quand DJANGO_DEBUG n'est pas 1.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "core",
    "accounts",
    "datasets",
    "automl",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Modèle utilisateur personnalisé (connexion par e-mail). À définir avant la première migration.
AUTH_USER_MODEL = "accounts.User"

# Base de données : SQLite en local, PostgreSQL (Supabase) via DATABASE_URL.
# `or` plutôt qu'un défaut : une variable présente mais vide (cas du .env copié
# depuis .env.example) doit aussi retomber sur SQLite.
DATABASES = {
    "default": dj_database_url.parse(
        os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("en", "English")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# API REST : accès refusé par défaut, ouvert explicitement route par route.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.SessionAuth401",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # Limite les essais de connexion / d'inscription (par adresse IP).
    "DEFAULT_THROTTLE_RATES": {"auth": os.getenv("AUTH_THROTTLE_RATE", "10/min"), "upload": os.getenv("UPLOAD_THROTTLE_RATE", "30/hour"), "train": os.getenv("TRAIN_THROTTLE_RATE", "20/hour")},
    # Nombre de proxys de confiance devant l'API (0 = aucun : on lit l'IP directe).
    # Derrière un hébergeur, mettre 1 ; sinon l'IP pourrait être falsifiée.
    "NUM_PROXIES": int(os.getenv("NUM_PROXIES", "0")),
}

# Cookies de session et CSRF : HttpOnly, SameSite, Secure hors développement.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:5173")

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

if not DEBUG:
    SECURE_SSL_REDIRECT = os.getenv("DJANGO_SSL_REDIRECT", "1") == "1"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True


# --- E-mail ---------------------------------------------------------------
# En local, les e-mails s'affichent dans le terminal (aucun service à configurer).
# Pour envoyer de vrais e-mails, renseigner EMAIL_BACKEND et les variables EMAIL_*.
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "Prysma <no-reply@localhost>")

# --- Code de vérification de l'e-mail -------------------------------------
EMAIL_CODE_TTL_MINUTES = int(os.getenv("EMAIL_CODE_TTL_MINUTES", "10"))  # validité d'un code
EMAIL_CODE_MAX_ATTEMPTS = int(os.getenv("EMAIL_CODE_MAX_ATTEMPTS", "5"))  # essais par code
EMAIL_RESEND_SECONDS = int(os.getenv("EMAIL_RESEND_SECONDS", "60"))  # délai entre deux envois
EMAIL_SENDS_PER_HOUR = int(os.getenv("EMAIL_SENDS_PER_HOUR", "3"))  # plafond par adresse
EMAIL_SENDS_PER_DAY = int(os.getenv("EMAIL_SENDS_PER_DAY", "6"))

# --- Connexion avec Google ------------------------------------------------
# Identifiant client OAuth (console Google Cloud). Vide = bouton Google désactivé.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")


# --- Jeux de données (import) ----------------------------------------------
# Dossier PRIVÉ des fichiers importés (jamais servi directement par le web).
# Plus tard, le stockage pourra passer sur Supabase Storage sans changer le reste du code.
DATASET_STORAGE_DIR = Path(os.getenv("DATASET_STORAGE_DIR") or BASE_DIR / "private_data")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
MAX_DATASET_ROWS = int(os.getenv("MAX_DATASET_ROWS", "200000"))
MAX_DATASET_COLUMNS = int(os.getenv("MAX_DATASET_COLUMNS", "300"))
MAX_PROJECTS_PER_USER = int(os.getenv("MAX_PROJECTS_PER_USER", "50"))
MAX_DATASETS_PER_PROJECT = int(os.getenv("MAX_DATASETS_PER_PROJECT", "10"))
USER_STORAGE_QUOTA_MB = int(os.getenv("USER_STORAGE_QUOTA_MB", "200"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024  # corps hors fichiers ; les fichiers sont limités par MAX_UPLOAD_MB

MAX_CHARTS_PER_DATASET = int(os.getenv("MAX_CHARTS_PER_DATASET", "30"))
MAX_DASHBOARDS_PER_PROJECT = int(os.getenv("MAX_DASHBOARDS_PER_PROJECT", "10"))
MAX_CHARTS_PER_DASHBOARD = int(os.getenv("MAX_CHARTS_PER_DASHBOARD", "12"))

MAX_MODELS_PER_DATASET = int(os.getenv("MAX_MODELS_PER_DATASET", "10"))
AUTOML_SYNC = False  # True : entraîne dans la requête (tests)
