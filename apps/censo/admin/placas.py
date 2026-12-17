"""«Placas QR»: entrada del panel que abre el generador del sitio con la sesión del panel.

El generador vive en el front. Aquí se emite el token de administración de la API y se manda al
sitio en el fragmento de la URL, que el navegador no envía a ningún servidor.
"""

from urllib.parse import urlencode

from django.conf import settings
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.urls import path
from unfold.admin import ModelAdmin

from apps.censo.models import PlacasQR
from apps.core.sesion_admin import crear_token, es_admin
from config.constantes.panel import PAGINA_ADMIN, RUTA_DE_PLACAS_EN_EL_SITIO


@admin.register(PlacasQR)
class PlacasQRAdmin(ModelAdmin):
    """Una sección sin registros: entrar en ella lleva al generador."""

    # El panel los pide a toda sección, aunque esta no muestre filas
    list_per_page = PAGINA_ADMIN

    def has_module_permission(self, request):
        return self.has_view_permission(request)

    def has_view_permission(self, request, obj=None):
        """Las mismas cuentas que el listado de la API; sin `URL_SITIO` no hay a dónde ir."""
        return bool(settings.URL_SITIO) and es_admin(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        """Solo la entrada: sin pantallas de registro."""
        nombre = f"{self.opts.app_label}_{self.opts.model_name}_changelist"
        return [path("", self.admin_site.admin_view(self.changelist_view), name=nombre)]

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            raise PermissionDenied
        token, expira_en = crear_token(request.user)
        sesion = urlencode(
            {
                "token": token,
                "expira_en": expira_en.isoformat(),
                "usuario": request.user.get_username(),
            }
        )
        return HttpResponseRedirect(f"{settings.URL_SITIO}{RUTA_DE_PLACAS_EN_EL_SITIO}#{sesion}")
