"""Papelera del panel: los árboles eliminados, con quién, cuándo y por qué.

Desde aquí se restauran o se eliminan en definitiva (siempre por el servicio de papelera, que deja
el rastro en el historial). Los permisos de cada rol vienen de la migración de grupos.
"""

from django.contrib import admin, messages
from unfold.admin import ModelAdmin

from apps.censo.admin.catalogos import ColumnasDeEspecie
from apps.censo.admin.listas import ChipsDeEstado, filtro_relacionado
from apps.censo.models import Arbol, ArbolEnPapelera
from apps.censo.servicios import papelera
from config.constantes.general import TOPE_DESTACADOS_POR_SECTOR
from config.constantes.panel import MENSAJE_RESTAURADO_SIN_DESTACADO, PAGINA_ADMIN


@admin.register(ArbolEnPapelera)
class PapeleraAdmin(ChipsDeEstado, ColumnasDeEspecie, ModelAdmin):
    """Los árboles eliminados: quién, cuándo y por qué. Se restauran o se eliminan en definitiva."""

    list_display = (
        "codigo",
        "miniatura",
        "sector",
        "nombre_comun",
        "chip_ejemplo",
        "eliminado_por",
        "eliminado_en",
        "motivo_eliminacion",
    )
    list_filter = (filtro_relacionado("sector", "sector"), "demo")
    list_per_page = PAGINA_ADMIN
    search_fields = (
        "codigo",
        "especie__nombre_comun",
        "especie__nombre_cientifico",
        "especie__alias",
        "motivo_eliminacion",
    )
    list_select_related = ("sector", "especie", "eliminado_por")
    ordering = ("-eliminado_en",)
    actions = ["restaurar"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        """La papelera solo se mira: no se edita (restaurar es una acción aparte)."""
        return False

    def has_restaurar_permission(self, request):
        return request.user.has_perm(f"{self.opts.app_label}.change_arbolenpapelera")

    def get_actions(self, request):
        acciones = super().get_actions(request)
        if "delete_selected" in acciones:
            funcion, nombre, _ = acciones["delete_selected"]
            acciones["delete_selected"] = (funcion, nombre, "Eliminar definitivamente")
        return acciones

    @admin.action(description="Restaurar los árboles elegidos", permissions=["restaurar"])
    def restaurar(self, request, queryset):
        claves = list(queryset.values_list("pk", flat=True))
        for arbol in Arbol.todos.filter(pk__in=claves):
            resultado = papelera.restaurar(arbol, request.user)
            if resultado.perdio_destacado:
                aviso = MENSAJE_RESTAURADO_SIN_DESTACADO.format(
                    codigo=arbol.codigo, tope=TOPE_DESTACADOS_POR_SECTOR
                )
                self.message_user(request, aviso, messages.WARNING)
        self.message_user(request, f"{len(claves)} árbol(es) restaurado(s).", messages.SUCCESS)

    def delete_model(self, request, obj):
        self.delete_queryset(request, [obj])

    def delete_queryset(self, request, queryset):
        """Eliminar en definitiva: se pasa por el servicio para dejar el rastro en el historial."""
        for proxy in list(queryset):
            try:
                papelera.eliminar_definitivamente(Arbol.todos.get(pk=proxy.pk), request.user)
            except ValueError as error:
                self.message_user(request, str(error), messages.ERROR)
