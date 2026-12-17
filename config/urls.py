"""Rutas raíz: toda la API cuelga de PREFIJO_API y el admin de ADMIN_RUTA."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.censo.api.views import foto_de_arbol
from config.constantes.fotos import CARPETA_FOTOS
from config.constantes.general import PREFIJO_API

handler404 = "apps.core.excepciones.no_encontrado"
handler500 = "apps.core.excepciones.error_interno"

urlpatterns = [
    path(settings.ADMIN_RUTA, admin.site.urls),
    path(PREFIJO_API, include("apps.core.api.urls")),
    path(PREFIJO_API, include("apps.censo.api.urls")),
    path(f"{settings.MEDIA_URL.lstrip('/')}{CARPETA_FOTOS}/<str:nombre>", foto_de_arbol),
]
