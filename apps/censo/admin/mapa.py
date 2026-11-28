"""Mapa editable del panel: el widget con capas, el contexto y la conversión de coordenadas.

El widget es el de GeoDjango (OpenLayers) con capas de fondo (Esri si hay clave, OpenStreetMap si
no), los sectores y los demás árboles de referencia y la sincronía entre el pin y las coordenadas.
Dos endpoints JSON del propio admin convierten coordenadas y entregan el contexto. La lógica vive
en `servicios/mapa_del_panel.py`.
"""

from django.conf import settings
from django.contrib.gis.admin.options import GeoModelAdminMixin
from django.contrib.gis.forms import OpenLayersWidget
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.urls import path, reverse

import config.constantes.geometrias as constantes_geometrias
import config.constantes.mapa as constantes_mapa
from apps.censo.servicios import mapa_del_panel

CAMPOS_DEL_MAPA = {
    campo: f"id_{campo}"
    for campo in (
        constantes_mapa.CAMPO_UTM_ESTE_ADMIN,
        constantes_mapa.CAMPO_UTM_NORTE_ADMIN,
        constantes_mapa.CAMPO_LATITUD_ADMIN,
        constantes_mapa.CAMPO_LONGITUD_ADMIN,
    )
}
"""Identificador (en la página) de cada campo que acompaña al pin."""

# --- el widget ---------------------------------------------------------------------------------


class MapaEditable(OpenLayersWidget):
    """OpenLayers con capas de fondo, contexto de solo lectura y sincronía con las coordenadas."""

    template_name = "admin/censo/mapa/widget.html"
    map_srid = constantes_mapa.SRID_MAPA_ADMIN
    vinculos = None

    def configurar(self, url_convertir, url_contexto, parametros_contexto, campos=None):
        """Las rutas y los campos con que el JavaScript del mapa habla con el panel."""
        self.vinculos = {
            "url_convertir": url_convertir,
            "url_contexto": url_contexto,
            "parametros_contexto": parametros_contexto,
            "campos": campos,
        }

    def get_context(self, name, value, attrs):
        contexto = super().get_context(name, value, attrs)
        capas = mapa_del_panel.capas_de_fondo(settings.ESRI_CLAVE)
        contexto["capas"] = capas
        contexto["id_configuracion"] = f"{contexto['id']}_configuracion"
        contexto["ancho_px"], contexto["alto_px"] = (
            constantes_mapa.MAPA_ADMIN_ANCHO_PX,
            constantes_mapa.MAPA_ADMIN_ALTO_PX,
        )
        contexto["configuracion"] = {
            "capas": capas,
            "capa_inicial": capas[0]["id"],
            "zoom_maximo": constantes_mapa.ZOOM_MAXIMO_MAPA_ADMIN,
            "srid_mapa": self.map_srid,
            "estilos": constantes_mapa.ESTILOS_MAPA_ADMIN,
            "textos": constantes_mapa.TEXTOS_MAPA_ADMIN,
            **(self.vinculos or {}),
        }
        return contexto


# --- el admin ----------------------------------------------------------------------------------


class MapaEditableAdmin(GeoModelAdminMixin):
    """Mezcla de los admins con mapa: widget, rutas JSON y configuración del widget por registro."""

    gis_widget = MapaEditable
    gis_widget_kwargs = {
        "attrs": {
            "default_lon": constantes_mapa.MAPA_ADMIN_LON,
            "default_lat": constantes_mapa.MAPA_ADMIN_LAT,
            "default_zoom": constantes_mapa.MAPA_ADMIN_ZOOM,
        }
    }
    campo_del_mapa = "ubicacion"
    parametro_de_contexto = "arbol"
    con_coordenadas = False

    def _nombre(self, sufijo):
        return f"{self.opts.app_label}_{self.opts.model_name}_{sufijo}"

    def get_urls(self):
        vistas = (
            ("mapa/convertir/", self.convertir_coordenadas, "convertir_coordenadas"),
            ("mapa/contexto/", self.contexto_del_mapa, "contexto_del_mapa"),
        )
        propias = [
            path(ruta, self.admin_site.admin_view(vista), name=self._nombre(nombre))
            for ruta, vista, nombre in vistas
        ]
        return [*propias, *super().get_urls()]

    def get_form(self, request, obj=None, change=False, **kwargs):
        formulario = super().get_form(request, obj, change=change, **kwargs)
        campo = formulario.base_fields.get(self.campo_del_mapa)
        if campo is not None and isinstance(campo.widget, MapaEditable):
            registro = {self.parametro_de_contexto: obj.pk} if obj and obj.pk else {}
            campo.widget.configurar(
                reverse(f"admin:{self._nombre('convertir_coordenadas')}"),
                reverse(f"admin:{self._nombre('contexto_del_mapa')}"),
                registro,
                CAMPOS_DEL_MAPA if self.con_coordenadas else None,
            )
        return formulario

    # --- rutas JSON ---------------------------------------------------------------------------

    def convertir_coordenadas(self, request):
        """Convierte UTM a grados (o al revés) y dice si el punto cae en el campus."""
        self._exigir_cambio(request)
        respuesta = mapa_del_panel.convertir_parametros(request.GET)
        return JsonResponse(respuesta, status=400 if "utm_este_m" not in respuesta else 200)

    def contexto_del_mapa(self, request):
        """Los sectores y los árboles de referencia, sin el registro que se está editando."""
        self._exigir_cambio(request)
        parametro = request.GET.get(self.parametro_de_contexto)
        try:
            identificador = int(parametro) if parametro else None
        except ValueError:
            identificador = -1
        if identificador is not None and identificador < 0 or not (parametro or "").isascii():
            return JsonResponse(
                {"mensaje": constantes_geometrias.MENSAJE_IDENTIFICADOR_ILEGIBLE}, status=400
            )
        argumentos = {f"{self.parametro_de_contexto}_id": identificador}
        return JsonResponse(mapa_del_panel.contexto_del_mapa(**argumentos))

    def _exigir_cambio(self, request):
        if not self.has_change_permission(request):
            raise PermissionDenied
