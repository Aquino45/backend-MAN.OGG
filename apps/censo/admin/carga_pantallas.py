"""Armado de las pantallas de «Cargar planilla»: las rutas de cada lote y el contexto de cada vista.

Es la parte que no decide nada del flujo: arma las URL del lote, la pantalla de revisión (con lo
que el usuario ya escribió) y la respuesta con la plantilla y los textos. El flujo (subir, revisar,
confirmar, cancelar) y los permisos están en `carga.py`.
"""

from django.template.response import TemplateResponse
from django.urls import reverse

from apps.censo.servicios.lote_carga import campos_a_corregir
from config.constantes.carga import (
    PREFIJO_CAMPO_CARGA,
    PREFIJO_CONSERVAR_CARGA,
    TEXTOS_CARGA_PLANILLA,
    TIPO_CAMPO_LISTA,
)


class PantallasDeCarga:
    """Mezcla del admin «Cargar planilla»: URL del lote y armado de cada pantalla."""

    def _url(self, nombre, lote):
        return reverse(
            f"admin:{self.opts.app_label}_{self.opts.model_name}_{nombre}", args=[lote.pk]
        )

    def _url_de_subida(self):
        return reverse(f"admin:{self.opts.app_label}_{self.opts.model_name}_changelist")

    def _pantalla_de_revision(self, request, lote, filas, activos, enviado):
        """Las filas con problemas; con `enviado` (el POST) se conserva lo que el usuario puso."""
        revisadas = []
        for fila in filas:
            campos = campos_a_corregir(fila, activos)
            for campo in campos:
                nombre = f"{PREFIJO_CAMPO_CARGA}{fila.pk}-{campo['campo']}"
                if enviado is not None:
                    campo["valor"] = enviado.get(nombre, campo["valor"])
                campo["nombre"] = nombre
                campo["en_planilla"] = (
                    TEXTOS_CARGA_PLANILLA["texto_en_planilla"].format(
                        valor=campo["valor_en_planilla"]
                    )
                    if campo["valor_en_planilla"]
                    else ""
                )
                campo["fuera_de_la_lista"] = (
                    campo["tipo"] == TIPO_CAMPO_LISTA
                    and campo["valor"] != ""
                    and campo["valor"] not in campo["opciones"]
                )
            revisadas.append(
                {
                    "fila": fila,
                    "motivos": [motivo["porque"] for motivo in fila.motivos],
                    "campos": campos,
                    "nombre_conservar": f"{PREFIJO_CONSERVAR_CARGA}{fila.pk}",
                    "conservar": enviado is not None
                    and bool(enviado.get(f"{PREFIJO_CONSERVAR_CARGA}{fila.pk}")),
                }
            )
        marcados = sum(1 for revisada in revisadas if revisada["conservar"])
        contador = TEXTOS_CARGA_PLANILLA["formato_contador_marcados"].format(
            marcados=marcados, total=len(revisadas)
        )
        return self._pantalla(
            request, "revisar", lote=lote, revisadas=revisadas, contador_marcados=contador
        )

    def _pantalla(self, request, plantilla, **contexto):
        textos = TEXTOS_CARGA_PLANILLA
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.opts,
            "title": textos["titulo"],
            "textos": textos,
            "url_de_subida": self._url_de_subida(),
            **contexto,
        }
        return TemplateResponse(request, f"admin/censo/carga/{plantilla}.html", contexto)
