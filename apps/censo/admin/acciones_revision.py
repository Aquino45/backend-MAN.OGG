"""Acciones del listado de árboles para aprobar a mano o enviar a revisión.

«Aprobar y sacar de revisión» solo actúa sobre los árboles en revisión y «Enviar a revisión», sobre
los publicados; las demás filas se omiten con aviso. Las dos piden confirmar en una pantalla
intermedia y las dos exigen el permiso de cambiar árboles. Funcionan con «seleccionar todos los N
resultados» del filtro (el formulario de confirmación vuelve a la misma URL, con su filtro).
"""

from django.contrib import admin, messages
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.db import transaction
from django.template.response import TemplateResponse

from apps.censo.servicios import aprobacion_manual
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from config.constantes.revision_manual import (
    AVISO_APROBADOS,
    AVISO_ASUMIR_REVISION,
    AVISO_ENVIADOS,
    AVISO_MOTIVO_OBLIGATORIO,
    AVISO_NADA_QUE_APROBAR,
    AVISO_NADA_QUE_ENVIAR,
    AVISO_OMITIDOS_APROBAR,
    AVISO_OMITIDOS_ENVIAR,
    CAMPO_ASUMO_REVISION,
    CAMPO_CONFIRMAR_REVISION,
    CAMPO_MOTIVO_REVISION,
    DESCRIPCION_ACCION_APROBAR,
    DESCRIPCION_ACCION_ENVIAR,
    PLANTILLA_CONFIRMAR_REVISION,
    TITULO_APROBAR,
    TITULO_ENVIAR,
)

ACCIONES_DE_REVISION = ["aprobar_y_sacar_de_revision", "enviar_a_revision"]


class AccionesDeRevisionAdmin:
    """Mezcla para el admin de árboles con las dos acciones de revisión manual."""

    @admin.action(description=DESCRIPCION_ACCION_APROBAR, permissions=["change"])
    def aprobar_y_sacar_de_revision(self, request, queryset):
        return self._revision_manual(request, queryset, aprobar=True)

    @admin.action(description=DESCRIPCION_ACCION_ENVIAR, permissions=["change"])
    def enviar_a_revision(self, request, queryset):
        return self._revision_manual(request, queryset, aprobar=False)

    def _revision_manual(self, request, queryset, aprobar):
        estado = ESTADO_REGISTRO_EN_REVISION if aprobar else ESTADO_REGISTRO_PUBLICADO
        elegibles = list(queryset.filter(estado_registro=estado).order_by("codigo"))
        omitidos = queryset.count() - len(elegibles)
        if not elegibles:
            self.message_user(
                request,
                AVISO_NADA_QUE_APROBAR if aprobar else AVISO_NADA_QUE_ENVIAR,
                messages.WARNING,
            )
            return None
        motivo = request.POST.get(CAMPO_MOTIVO_REVISION, "").strip()
        error = None
        if request.POST.get(CAMPO_CONFIRMAR_REVISION):
            error = self._error_de_confirmacion(request, aprobar, motivo)
            if error is None:
                self._aplicar(request, elegibles, omitidos, aprobar, motivo)
                return None
        return self._pantalla(request, elegibles, omitidos, aprobar, motivo, error)

    @staticmethod
    def _error_de_confirmacion(request, aprobar, motivo):
        if aprobar and not request.POST.get(CAMPO_ASUMO_REVISION):
            return AVISO_ASUMIR_REVISION
        if not aprobar and not motivo:
            return AVISO_MOTIVO_OBLIGATORIO
        return None

    def _aplicar(self, request, arboles, omitidos, aprobar, motivo):
        with transaction.atomic():
            for arbol in arboles:
                if aprobar:
                    aprobacion_manual.aprobar(arbol, request.user)
                else:
                    aprobacion_manual.enviar_a_revision(arbol, request.user, motivo)
        aviso = AVISO_APROBADOS if aprobar else AVISO_ENVIADOS
        self.message_user(request, aviso.format(total=len(arboles)), messages.SUCCESS)
        if omitidos:
            omitido = AVISO_OMITIDOS_APROBAR if aprobar else AVISO_OMITIDOS_ENVIAR
            self.message_user(request, omitido.format(omitidos=omitidos), messages.WARNING)

    def _pantalla(self, request, arboles, omitidos, aprobar, motivo, error):
        con_motivos, clases = aprobacion_manual.categorias_de_motivos(arboles)
        contexto = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": TITULO_APROBAR if aprobar else TITULO_ENVIAR,
            "aprobar": aprobar,
            "total": len(arboles),
            "con_motivos": con_motivos,
            "clases_de_motivos": sorted(clases.items(), key=lambda par: (-par[1], par[0])),
            "omitidos": omitidos,
            "error": error,
            "motivo": motivo,
            "accion": request.POST.get("action"),
            "consulta": f"?{request.GET.urlencode()}" if request.GET else "",
            "seleccionados": request.POST.getlist(ACTION_CHECKBOX_NAME),
            "select_across": request.POST.get("select_across", "0"),
            "campo_confirmar": CAMPO_CONFIRMAR_REVISION,
            "campo_asumo": CAMPO_ASUMO_REVISION,
            "campo_motivo": CAMPO_MOTIVO_REVISION,
        }
        return TemplateResponse(request, PLANTILLA_CONFIRMAR_REVISION, contexto)
