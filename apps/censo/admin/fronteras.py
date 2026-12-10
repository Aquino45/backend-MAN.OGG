"""Fronteras del sector en el panel: el polígono editable en el mapa y su vista previa.

Si el polígono nuevo deja árboles fuera, el formulario pide «Guardar igual»; al guardar la frontera
se recalcula la calidad de los árboles del sector. La lógica vive en
`servicios/fronteras_del_sector.py`.
"""

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError

import config.constantes.geometrias as constantes_geometrias
from apps.censo.admin.mapa import MapaEditableAdmin
from apps.censo.servicios import fronteras_del_sector


class FormularioDeSector(forms.ModelForm):
    """El sector con vista previa: si el polígono nuevo deja árboles fuera, pide «Guardar igual»."""

    pide_confirmar = False

    def clean(self):
        datos = super().clean()
        nuevo = datos.get("geom")
        if self.instance.pk is None or nuevo is None or "geom" not in self.changed_data:
            return datos
        cuantos = fronteras_del_sector.contar_arboles_fuera(self.instance.pk, nuevo)
        if cuantos and not self.data.get(constantes_geometrias.CAMPO_GUARDAR_IGUAL):
            self.pide_confirmar = True
            raise ValidationError(fronteras_del_sector.mensaje_vista_previa(cuantos))
        return datos


class FronterasDelSectorAdmin(MapaEditableAdmin):
    """Los sectores con su frontera editable en el mapa; al guardarla se recalcula su calidad."""

    campo_del_mapa = "geom"
    parametro_de_contexto = "sector"
    form = FormularioDeSector
    change_form_template = "admin/censo/sector/change_form.html"

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        textos = {
            "campo_guardar_igual": constantes_geometrias.CAMPO_GUARDAR_IGUAL,
            "etiqueta_guardar_igual": constantes_geometrias.ETIQUETA_GUARDAR_IGUAL,
        }
        return super().changeform_view(
            request, object_id, form_url, {**textos, **(extra_context or {})}
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change or "geom" not in form.changed_data:
            return
        resultado = fronteras_del_sector.recalcular_calidad_del_sector(obj)
        if resultado.a_revision:
            aviso = fronteras_del_sector.mensaje_a_revision(resultado.a_revision)
            self.message_user(request, aviso, messages.WARNING)
