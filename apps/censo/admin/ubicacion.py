"""Ubicación del árbol en el panel: formulario con pin o coordenadas UTM y marca de ubicación.

El formulario acepta el pin del mapa o las coordenadas UTM (la latitud y la longitud solo se
leen), avisa si el punto cae fuera del campus y el admin marca el árbol cuando la ubicación cambia
por el panel. La lógica vive en `servicios/geometrias.py`.
"""

from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.gis.geos import Point
from django.core.exceptions import ValidationError
from django.utils import timezone

import config.constantes.general as constantes_general
import config.constantes.geometrias as constantes_geometrias
import config.constantes.mapa as constantes_mapa
import config.constantes.permisos as constantes_permisos
from apps.censo.admin.mapa import MapaEditableAdmin
from apps.censo.servicios import geometrias, mapa_del_panel

FIELDSET_UBICACION = (
    "Ubicación",
    {
        "fields": (
            "ubicacion",
            (constantes_mapa.CAMPO_UTM_ESTE_ADMIN, constantes_mapa.CAMPO_UTM_NORTE_ADMIN),
            (constantes_mapa.CAMPO_LATITUD_ADMIN, constantes_mapa.CAMPO_LONGITUD_ADMIN),
            "ubicacion_editada_en_panel",
            "fecha_ubicacion_editada",
        ),
        "description": constantes_mapa.AYUDA_UBICACION_ADMIN,
    },
)
"""Sección «Ubicación» del formulario del árbol."""


# --- el formulario del árbol ---------------------------------------------------------------------


def _coordenada(etiqueta):
    return forms.DecimalField(
        label=etiqueta,
        required=False,
        max_digits=constantes_mapa.DIGITOS_FORMULARIO_UTM,
        decimal_places=constantes_mapa.DECIMALES_FORMULARIO_UTM,
    )


class FormularioDeArbol(forms.ModelForm):
    """El árbol con su ubicación por pin o por coordenadas UTM; la latitud y la longitud se leen."""

    utm_este_m = _coordenada(constantes_mapa.ETIQUETA_UTM_ESTE_ADMIN)
    utm_norte_m = _coordenada(constantes_mapa.ETIQUETA_UTM_NORTE_ADMIN)
    latitud = forms.CharField(
        label=constantes_mapa.ETIQUETA_LATITUD_ADMIN, required=False, disabled=True
    )
    longitud = forms.CharField(
        label=constantes_mapa.ETIQUETA_LONGITUD_ADMIN, required=False, disabled=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        inicial = self.instance.ubicacion
        self._ubicacion_inicial = inicial.clone() if inicial else None
        self.ubicacion_cambio = False
        if inicial is not None:
            latitud, longitud = geometrias.utm_a_grados(inicial.x, inicial.y)
            decimales = constantes_mapa.DECIMALES_FORMULARIO_UTM
            self.initial[constantes_mapa.CAMPO_UTM_ESTE_ADMIN] = round(
                Decimal(inicial.x), decimales
            )
            self.initial[constantes_mapa.CAMPO_UTM_NORTE_ADMIN] = round(
                Decimal(inicial.y), decimales
            )
            self.initial[constantes_mapa.CAMPO_LATITUD_ADMIN] = f"{latitud:.6f}"
            self.initial[constantes_mapa.CAMPO_LONGITUD_ADMIN] = f"{longitud:.6f}"

    def clean(self):
        datos = super().clean()
        este, norte = (
            datos.get(constantes_mapa.CAMPO_UTM_ESTE_ADMIN),
            datos.get(constantes_mapa.CAMPO_UTM_NORTE_ADMIN),
        )
        if (este is None) != (norte is None):
            raise ValidationError(constantes_geometrias.MENSAJE_PIDE_ESTE_Y_NORTE)
        escritas = {
            constantes_mapa.CAMPO_UTM_ESTE_ADMIN,
            constantes_mapa.CAMPO_UTM_NORTE_ADMIN,
        } & set(self.changed_data)
        if este is not None and escritas:
            datos["ubicacion"] = Point(
                float(este), float(norte), srid=constantes_general.SRID_UTM_CENSO
            )
            self._errors.pop("ubicacion", None)
        nueva = datos.get("ubicacion")
        self.ubicacion_cambio = self._cambio_la_ubicacion(nueva)
        if self.ubicacion_cambio and nueva is not None and not geometrias.esta_en_el_campus(nueva):
            self.add_error(
                "ubicacion",
                constantes_geometrias.MENSAJE_FUERA_DEL_CAMPUS.format(
                    margen_m=constantes_geometrias.MARGEN_CAMPUS_M
                ),
            )
        return datos

    def _cambio_la_ubicacion(self, nueva):
        inicial = self._ubicacion_inicial
        if nueva is None:
            return False
        if inicial is None:
            return True
        return inicial.distance(nueva) > constantes_geometrias.TOLERANCIA_MISMA_UBICACION_M


class UbicacionDelArbolAdmin(MapaEditableAdmin):
    """El admin de árboles: coordenadas con el pin, marca de ubicación y aviso de sector."""

    con_coordenadas = True
    form = FormularioDeArbol

    def get_readonly_fields(self, request, obj=None):
        """La fecha nunca se edita; la marca, solo quien también edita las fronteras."""
        campos = [*super().get_readonly_fields(request, obj), "fecha_ubicacion_editada"]
        permiso = f"{self.opts.app_label}.{constantes_permisos.PERMISO_EDITAR_MARCA_UBICACION}"
        if not request.user.has_perm(permiso):
            campos.append("ubicacion_editada_en_panel")
        return campos

    def save_model(self, request, obj, form, change):
        """Una ubicación nueva marca el árbol (salvo que la casilla se cambie a la vez) y avisa."""
        cambio = getattr(form, "ubicacion_cambio", False)
        if cambio and "ubicacion_editada_en_panel" not in form.changed_data:
            obj.ubicacion_editada_en_panel = True
            obj.fecha_ubicacion_editada = timezone.now()
        if "ubicacion_editada_en_panel" in form.changed_data:
            obj.fecha_ubicacion_editada = mapa_del_panel.fecha_de_la_marca(
                obj.ubicacion_editada_en_panel, timezone.now()
            )
        super().save_model(request, obj, form, change)
        if cambio and obj.ubicacion is not None:
            texto, es_aviso = mapa_del_panel.mensaje_de_sector(obj)
            self.message_user(request, texto, messages.WARNING if es_aviso else messages.INFO)
