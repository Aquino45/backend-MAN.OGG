"""Configuración de Django: todo sale del entorno (.env) y los secretos no tienen defecto."""

from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import environ
from csp.constants import NONE, SELF, UNSAFE_EVAL, UNSAFE_INLINE

from config.constantes.fotos import CARPETA_MEDIOS, URL_MEDIOS
from config.constantes.mapa import ESRI_URL_MOSAICOS, OSM_URL_MOSAICOS
from config.constantes.seguridad import (
    AMBITO_LIMITE_DETALLE,
    AMBITO_LIMITE_LISTA,
    CABECERAS_DE_IP_TRAS_PROXY,
    CDN_OPENLAYERS,
    ESQUEMAS_DE_FUENTE_EN_LINEA,
    ESQUEMAS_DE_IMAGEN_EN_LINEA,
    FORMATO_REGISTRO_ACCESOS,
    INTENTOS_FALLIDOS_MAXIMOS_POR_DEFECTO,
    LARGO_MINIMO_CLAVE,
    MINUTOS_DE_BLOQUEO_POR_DEFECTO,
    MINUTOS_DE_INACTIVIDAD_POR_DEFECTO,
    NOMBRE_REGISTRO_ACCESOS,
    PLANTILLA_BLOQUEO,
    SEGUNDOS_POR_MINUTO,
)
from config.unfold import UNFOLD  # noqa: F401  (Unfold lee `settings.UNFOLD`)

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()

SECRET_KEY = env.str("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT")
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS")
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", default=not DEBUG
)
SECURE_HSTS_PRELOAD = env.bool("DJANGO_SECURE_HSTS_PRELOAD", default=not DEBUG)
"""HSTS con subdominios y precarga: encendidos por defecto en producción (`DEBUG` apagado)."""
if env.bool("DJANGO_TRAS_PROXY_HTTPS", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = env.bool("DJANGO_SESSION_COOKIE_SECURE")
CSRF_COOKIE_SECURE = env.bool("DJANGO_CSRF_COOKIE_SECURE")
SECURE_REFERRER_POLICY = env.str(
    "DJANGO_REFERRER_POLICY", default="strict-origin-when-cross-origin"
)
"""Qué Referer mandan las páginas del panel a otros sitios. Con la política por defecto de Django
(same-origin) el navegador pide los mosaicos del mapa sin Referer y OpenStreetMap los bloquea;
esta envía solo el origen, nunca la ruta."""


def _origen(url):
    """Esquema y servidor de una URL: lo que la política de contenido pide para dejarla pasar."""
    partes = urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}"


_ORIGENES_DE_MOSAICOS = [_origen(ESRI_URL_MOSAICOS), _origen(OSM_URL_MOSAICOS)]
_POLITICA_DE_CONTENIDO = {
    "DIRECTIVES": {
        "default-src": [SELF],
        # 'unsafe-inline' porque la plantilla del mapa lleva scripts y estilos en línea;
        # 'unsafe-eval' porque Alpine.js, que usa Unfold, evalúa expresiones de x-data.
        "script-src": [SELF, UNSAFE_INLINE, UNSAFE_EVAL, CDN_OPENLAYERS],
        "style-src": [SELF, UNSAFE_INLINE, CDN_OPENLAYERS],
        "img-src": [SELF, *ESQUEMAS_DE_IMAGEN_EN_LINEA, *_ORIGENES_DE_MOSAICOS],
        "connect-src": [SELF, *_ORIGENES_DE_MOSAICOS],
        "font-src": [SELF, *ESQUEMAS_DE_FUENTE_EN_LINEA],
        "object-src": [NONE],
        "base-uri": [SELF],
        "form-action": [SELF],
        "frame-ancestors": [NONE],
    }
}
if env.bool("DJANGO_CSP_OBLIGATORIA", default=False):
    CONTENT_SECURITY_POLICY = _POLITICA_DE_CONTENIDO
else:
    CONTENT_SECURITY_POLICY_REPORT_ONLY = _POLITICA_DE_CONTENIDO
"""Política de contenido: solo informa (cabecera Report-Only) hasta que
`DJANGO_CSP_OBLIGATORIA=true` la vuelve obligatoria. Sin `report-uri`: no hay ruta que reciba
los informes."""

ADMIN_RUTA = env.str("ADMIN_RUTA")

URL_SITIO = env.str("URL_SITIO", default="").strip().rstrip("/")
if urlsplit(URL_SITIO).scheme not in ("http", "https"):
    URL_SITIO = ""
"""Dirección pública del sitio (el front), para la sección «Placas QR» del panel. Sin ella, o sin
http o https, la sección no aparece."""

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
    "csp",
    "axes",
    "simple_history",
    "apps.core",
    "apps.censo",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "csp.middleware.CSPMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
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


def _base_de_datos(entorno, esquema):
    """Configuración PostGIS desde `DATABASE_URL` (nube) o desde `POSTGRES_*` (local)."""
    search_path = f"-c search_path={esquema},public"
    if entorno.str("DATABASE_URL", default=""):
        config = entorno.db("DATABASE_URL")
        config["ENGINE"] = "django.contrib.gis.db.backends.postgis"
        opciones = dict(config.get("OPTIONS") or {})
        previas = opciones.get("options")
        opciones["options"] = f"{previas} {search_path}".strip() if previas else search_path
        config["OPTIONS"] = opciones
    else:
        config = {
            "ENGINE": "django.contrib.gis.db.backends.postgis",
            "NAME": entorno.str("POSTGRES_DB"),
            "USER": entorno.str("POSTGRES_USER"),
            "PASSWORD": entorno.str("POSTGRES_PASSWORD"),
            "HOST": entorno.str("DB_HOST"),
            "PORT": entorno.str("DB_PUERTO"),
            "OPTIONS": {"options": search_path},
        }
    config["CONN_MAX_AGE"] = entorno.int("DB_CONN_MAX_AGE", default=0)
    config["CONN_HEALTH_CHECKS"] = True
    return config


DATABASES = {"default": _base_de_datos(env, DB_ESQUEMA)}

CORS_ALLOWED_ORIGINS = env.list("CORS_ORIGENES_PERMITIDOS")

API_LIMITE_ANONIMO = env.str("API_LIMITE_ANONIMO")

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Sin login de usuarios en la v1: la API no autentica (el admin usa su propia sesión).
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.seguridad.SoloLectura"],
    "DEFAULT_THROTTLE_CLASSES": [
        "apps.core.seguridad.LimiteAnonimo",
        "apps.core.seguridad.LimitePorTipoDeRuta",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anonimo": API_LIMITE_ANONIMO,
        AMBITO_LIMITE_LISTA: env.str("API_LIMITE_LISTA", default=API_LIMITE_ANONIMO),
        AMBITO_LIMITE_DETALLE: env.str("API_LIMITE_DETALLE", default=API_LIMITE_ANONIMO),
    },
    "EXCEPTION_HANDLER": "apps.core.excepciones.manejar_excepcion",
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": LARGO_MINIMO_CLAVE},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
"""Contraseñas del panel: ni parecidas al usuario, ni cortas, ni comunes, ni solo números."""

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
"""Argon2 guarda las claves nuevas; PBKDF2 solo lee las viejas y las pasa a Argon2 al entrar."""

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AXES_FAILURE_LIMIT = env.int(
    "PANEL_INTENTOS_FALLIDOS_MAXIMOS", default=INTENTOS_FALLIDOS_MAXIMOS_POR_DEFECTO
)
AXES_COOLOFF_TIME = timedelta(
    minutes=env.int("PANEL_MINUTOS_DE_BLOQUEO", default=MINUTOS_DE_BLOQUEO_POR_DEFECTO)
)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
"""Se bloquea la pareja usuario + IP: nadie puede dejar fuera a otra persona desde otra red."""
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = PLANTILLA_BLOQUEO
AXES_IPWARE_PROXY_COUNT = env.int("PANEL_PROXIES_DELANTE", default=None)
"""Proxies de confianza delante de la API; sin valor, no se confía en cabeceras de proxy."""
if AXES_IPWARE_PROXY_COUNT:
    AXES_IPWARE_META_PRECEDENCE_ORDER = CABECERAS_DE_IP_TRAS_PROXY

SESSION_COOKIE_AGE = (
    env.int("PANEL_MINUTOS_DE_INACTIVIDAD", default=MINUTOS_DE_INACTIVIDAD_POR_DEFECTO)
    * SEGUNDOS_POR_MINUTO
)
SESSION_SAVE_EVERY_REQUEST = True
"""La sesión del panel vence tras estos segundos sin actividad: cada pedido renueva el plazo."""

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"accesos": {"format": FORMATO_REGISTRO_ACCESOS}},
    "handlers": {
        "consola": {"class": "logging.StreamHandler", "formatter": "accesos"},
    },
    "loggers": {
        NOMBRE_REGISTRO_ACCESOS: {"handlers": ["consola"], "level": "INFO"},
    },
}
"""El registro de accesos (ingresos, intentos fallidos y salidas) sale por consola."""

LANGUAGE_CODE = "es-pe"
TIME_ZONE = env.str("TZ")
USE_I18N = True
USE_TZ = True

SIMPLE_HISTORY_HISTORY_CHANGE_REASON_USE_TEXT_FIELD = True
"""La razón de cada versión del historial lleva el motivo completo (texto largo)."""

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
MEDIA_URL = URL_MEDIOS
MEDIA_ROOT = Path(env.str("RUTA_MEDIOS", default=str(BASE_DIR / CARPETA_MEDIOS)))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
