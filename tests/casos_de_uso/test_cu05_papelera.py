"""CU-05 · Papelera: un árbol borrado deja de salir, se restaura y vuelve; el historial dice quién.

Cubre: RF-11, RNF-09

El Editor manda un árbol a la papelera con su motivo y el público deja de verlo; el Administrador
lo restaura y vuelve. El historial guarda, de cada paso, el usuario, la fecha y el motivo.
"""

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.censo.models import Arbol
from config.constantes.panel import CAMPO_MOTIVO_ELIMINACION
from tests.casos_de_uso.ayudas import (
    alta_en_el_panel,
    cartilla,
    codigos_publicos,
    mensajes,
    totales_por_sector,
)

pytestmark = pytest.mark.django_db

CODIGO = "S01-A001"
MOTIVO = "Se registró dos veces por error"


def test_borrar_y_restaurar_un_arbol_cambia_lo_que_ve_el_publico_y_deja_historial(
    instalacion_con_origen,
    cliente_administrador,
    cliente_editor,
    usuario_administrador,
    usuario_editor,
    cliente_api,
):
    alta_en_el_panel(cliente_administrador, CODIGO)
    assert codigos_publicos(cliente_api) == [CODIGO]
    sector_id = Arbol.objects.get(codigo=CODIGO).sector_id

    # el Editor lo manda a la papelera con su motivo
    antes_de_borrar = timezone.now()
    ruta_borrar = reverse("admin:censo_arbol_delete", args=[Arbol.objects.get(codigo=CODIGO).pk])
    respuesta = cliente_editor.post(
        ruta_borrar, {"post": "yes", CAMPO_MOTIVO_ELIMINACION: MOTIVO}, follow=True
    )
    despues_de_borrar = timezone.now()

    assert any("puede restaurarse" in aviso for aviso in mensajes(respuesta))
    assert cartilla(cliente_api, CODIGO).status_code == 404
    assert codigos_publicos(cliente_api) == []
    assert totales_por_sector(cliente_api)[sector_id] == 0
    assert not Arbol.objects.filter(codigo=CODIGO).exists()
    papelera = cliente_editor.get(reverse("admin:censo_arbolenpapelera_changelist"))
    contenido = papelera.content.decode()
    assert CODIGO in contenido and MOTIVO in contenido and usuario_editor.username in contenido

    # el Administrador lo restaura y vuelve a salir
    antes_de_restaurar = timezone.now()
    seleccion = [Arbol.todos.get(codigo=CODIGO).pk]
    cliente_administrador.post(
        reverse("admin:censo_arbolenpapelera_changelist"),
        {"action": "restaurar", "_selected_action": seleccion},
    )
    despues_de_restaurar = timezone.now()

    assert cartilla(cliente_api, CODIGO).status_code == 200
    assert codigos_publicos(cliente_api) == [CODIGO]
    assert totales_por_sector(cliente_api)[sector_id] == 1

    # el historial: alta, papelera (Editor, con su motivo) y restauración (Administrador)
    alta, papelera_version, restauracion = reversed(
        list(Arbol.todos.get(codigo=CODIGO).history.all())
    )
    assert alta.history_type == "+" and alta.history_user == usuario_administrador
    assert papelera_version.history_user == usuario_editor
    assert MOTIVO in papelera_version.history_change_reason
    assert antes_de_borrar <= papelera_version.history_date <= despues_de_borrar
    assert restauracion.history_user == usuario_administrador
    assert antes_de_restaurar <= restauracion.history_date <= despues_de_restaurar
    assert (papelera_version.eliminado_por, restauracion.eliminado_en) == (usuario_editor, None)
