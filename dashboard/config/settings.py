"""Django settings for the HmWz administration dashboard."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BASE_DIR.parent

_DEFAULT_SECRET_KEY = "development-only-change-before-production"
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    _DEFAULT_SECRET_KEY,
)
DEBUG = os.environ.get("DJANGO_DEBUG", "0").lower() in {"1", "true", "yes"}
if not DEBUG and SECRET_KEY == _DEFAULT_SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY is required in production.")
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core.apps.CoreConfig",
    "operations.apps.OperationsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]


def database_settings() -> dict[str, object]:
    """Build Django database settings from the configured PostgreSQL URL."""
    url = os.environ.get("DJANGO_DATABASE_URL") or os.environ.get("HMWZ_DATABASE_URL")
    if not url:
        if not DEBUG:
            raise RuntimeError(
                "DJANGO_DATABASE_URL or HMWZ_DATABASE_URL is required in production."
            )
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "dashboard-dev.sqlite3",
        }
    parsed = urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError("Django requires a PostgreSQL database URL.")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parsed.path.lstrip("/"),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "127.0.0.1",
        "PORT": parsed.port or 5432,
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"connect_timeout": 5},
    }


DATABASES = {"default": database_settings()}
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation."
        "UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "de-de"
TIME_ZONE = os.environ.get("HMWZ_TIMEZONE", "Europe/Berlin")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = Path(
    os.environ.get("HMWZ_STATIC_ROOT", str(PROJECT_DIR / "dashboard-static"))
)
STATICFILES_DIRS = [PROJECT_DIR / "assets"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
COOKIE_SECURE = os.environ.get("DJANGO_COOKIE_SECURE", "1").lower() in {
    "1",
    "true",
    "yes",
}
SESSION_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_SECURE = COOKIE_SECURE
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

HMWZ_BOT_SERVICE = os.environ.get("HMWZ_BOT_SERVICE", "discordbot.service")
HMWZ_BOT_PROJECT = Path(os.environ.get("HMWZ_BOT_PROJECT", str(PROJECT_DIR))).resolve()
HMWZ_BOT_LOG = Path(
    os.environ.get("HMWZ_BOT_LOG", str(HMWZ_BOT_PROJECT / "logs" / "bot.log"))
).resolve()
HMWZ_BOT_DATABASE = Path(
    os.environ.get("HMWZ_BOT_DATABASE", str(HMWZ_BOT_PROJECT / "data" / "data.db"))
).resolve()
HMWZ_BACKUP_ROOT = Path(
    os.environ.get("HMWZ_BACKUP_ROOT", str(PROJECT_DIR / "backups"))
).resolve()
HMWZ_BACKUP_RETENTION = max(
    1,
    int(os.environ.get("HMWZ_BACKUP_RETENTION", "10")),
)
HMWZ_BACKUP_MIN_FREE_MIB = max(
    0,
    int(os.environ.get("HMWZ_BACKUP_MIN_FREE_MIB", "256")),
)
HMWZ_PGADMIN_ENABLED = os.environ.get("HMWZ_PGADMIN_ENABLED", "0").lower() in {
    "1",
    "true",
    "yes",
}
HMWZ_PGADMIN_URL = os.environ.get("HMWZ_PGADMIN_URL", "/pgadmin/")
