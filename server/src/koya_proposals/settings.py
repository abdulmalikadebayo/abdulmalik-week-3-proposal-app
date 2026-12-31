import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

import dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
SERVER_DIR = BASE_DIR.parent

if (SERVER_DIR / ".env").exists():
    dotenv.read_dotenv(str(SERVER_DIR / ".env"))


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes")


def env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = env_bool("DEBUG")
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY is not set. Copy .env.template to .env.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "user",
    "proposal",
]

MIDDLEWARE = [
    "koya_proposals.middleware.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "koya_proposals.urls"
WSGI_APPLICATION = "koya_proposals.wsgi.application"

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

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", ""),
        "USER": os.environ.get("DB_USER", ""),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", ""),
        "PORT": os.environ.get("DB_PORT", "5432"),
        "OPTIONS": {
            "connect_timeout": 10,
            "sslmode": os.environ.get("DB_SSLMODE") or "prefer",
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PARSER_CLASSES": [
        "koya_proposals.parsers.SafeJSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_THROTTLE_RATES": {"login": "10/min"},
    # Trust one proxy (the load balancer) when working out who is calling.
    "NUM_PROXIES": int(os.environ.get("NUM_PROXIES") or 0),
    "EXCEPTION_HANDLER": "koya_proposals.exceptions.json_exception_handler",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-6")

PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:5173").rstrip("/")

# Email goes through Resend. Without a key, it goes to Mailpit, the local fake inbox.
# https://resend.com/docs/send-with-django-smtp
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
RESEND_SMTP_HOST = "smtp.resend.com"
RESEND_SMTP_PORT = 587
RESEND_SMTP_USERNAME = "resend"
MAILPIT_HOST = os.environ.get("MAILPIT_HOST", "").strip()

if RESEND_API_KEY:
    SMTP_OPTIONS = {
        "host": RESEND_SMTP_HOST,
        "port": RESEND_SMTP_PORT,
        "username": RESEND_SMTP_USERNAME,
        "password": RESEND_API_KEY,
        "use_tls": True,
    }
else:
    SMTP_OPTIONS = {"host": MAILPIT_HOST, "port": 1025}

MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {**SMTP_OPTIONS, "timeout": 20},
    }
}
EMAIL_CONFIGURED = bool(RESEND_API_KEY or MAILPIT_HOST)
DEFAULT_FROM_EMAIL = (
    os.environ.get("DEFAULT_FROM_EMAIL") or "Koya Talent <proposals@localhost>"
)
DAILY_EMAIL_LIMIT = int(os.environ.get("DAILY_EMAIL_LIMIT") or 30)

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Lagos"
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# The built React app. WhiteNoise serves its files and `views.frontend` its page.
FRONTEND_DIST = Path(
    os.environ.get("FRONTEND_DIST") or SERVER_DIR.parent / "frontend" / "dist"
)
if FRONTEND_DIST.exists():
    WHITENOISE_ROOT = FRONTEND_DIST

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
