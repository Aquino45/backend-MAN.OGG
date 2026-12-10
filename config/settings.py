"""Configuración de Django: todo sale del entorno (.env) y los secretos no tienen defecto."""

from pathlib import Path

import environ

from config.constantes.fotos import CARPETA_MEDIOS, URL_MEDIOS
from config.unfold import UNFOLD  # noqa: F401  (Unfold lee `settings.UNFOLD`)

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()

SECRET_KEY = env.str("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT")
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS")
SESSION_COOKIE_SECURE = env.bool("DJANGO_SESSION_COOKIE_SECURE")
CSRF_COOKIE_SECURE = env.bool("DJANGO_CSRF_COOKIE_SECURE")
SECURE_REFERRER_POLICY = env.str(
    "DJANGO_REFERRER_POLICY", default="strict-origin-when-cross-origin"
)
"""Qué Referer mandan las páginas del panel a otros sitios. Con la política por defecto de Django
(same-origin) el navegador pide los mosaicos del mapa sin Referer y OpenStreetMap los bloquea;
esta envía solo el origen, nunca la ruta."""

ADMIN_RUTA = env.str("ADMIN_RUTA")

ESRI_CLAVE = env.str("ESRI_CLAVE", default="")
"""Clave de ArcGIS Location Platform para la capa satelital del mapa del panel; sin ella el mapa
usa OpenStreetMap. Es un secreto: vive solo en el entorno."""

DB_ESQUEMA = env.str("DB_ESQUEMA")

INSTALLED_APPS = [
    "unfold",
    "unfold.contrib.simple_history",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework",
    "corsheaders",
    "simple_history",
    "apps.core",
    "apps.censo",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Plantillas que reemplazan a las de Unfold (que va primero en INSTALLED_APPS)
        "DIRS": [BASE_DIR / "config" / "plantillas"],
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
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env.str("POSTGRES_DB"),
        "USER": env.str("POSTGRES_USER"),
        "PASSWORD": env.str("POSTGRES_PASSWORD"),
        "HOST": env.str("DB_HOST"),
        "PORT": env.str("DB_PUERTO"),
        "OPTIONS": {"options": f"-c search_path={DB_ESQUEMA},public"},
    }
}

CORS_ALLOWED_ORIGINS = env.list("CORS_ORIGENES_PERMITIDOS")

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Sin login de usuarios en la v1: la API no autentica (el admin usa su propia sesión).
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.seguridad.SoloLectura"],
    "DEFAULT_THROTTLE_CLASSES": ["apps.core.seguridad.LimiteAnonimo"],
    "DEFAULT_THROTTLE_RATES": {"anonimo": env.str("API_LIMITE_ANONIMO")},
    "EXCEPTION_HANDLER": "apps.core.excepciones.manejar_excepcion",
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{nombre}"}
    for nombre in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
"""Contraseñas del panel: ni parecidas al usuario, ni cortas, ni comunes, ni solo números."""

LANGUAGE_CODE = "es-pe"
TIME_ZONE = env.str("TZ")
USE_I18N = True
USE_TZ = True

SIMPLE_HISTORY_HISTORY_CHANGE_REASON_USE_TEXT_FIELD = True
"""La razón de cada versión del historial lleva el motivo completo (texto largo)."""

STATIC_URL = "static/"
MEDIA_URL = URL_MEDIOS
MEDIA_ROOT = BASE_DIR / CARPETA_MEDIOS

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
