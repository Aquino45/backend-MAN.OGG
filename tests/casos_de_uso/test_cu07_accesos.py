"""CU-07 · Accesos: sin sesión no se entra al panel, el Editor no borra en definitiva y la API lee.

Cubre: RF-11, RNF-08, RNF-09

Tres puertas: el panel sin sesión manda al acceso, el Editor no puede eliminar en definitiva
desde la papelera (el Administrador sí) y la API pública rechaza todo lo que no sea lectura sin
cambiar nada en la base.
"""

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse

from apps.censo.models import Arbol, Sector
from config.constantes.general import PREFIJO_API
from config.constantes.panel import CAMPO_MOTIVO_ELIMINACION
from tests.casos_de_uso.ayudas import alta_en_el_panel, cartilla, ruta_api

pytestmark = pytest.mark.django_db

CODIGO = "S01-A001"
MOTIVO = "Se registró dos veces por error"
RECHAZOS_DE_LA_API = (403, 405)
METODOS_DE_ESCRITURA = ("post", "put", "patch", "delete")
CUERPO_DE_ESCRITURA = {"codigo": "S01-A999", "sector": 1, "fuente": "Intento por la API"}
PAGINAS_DEL_PANEL = [
    "admin:index",
    "admin:censo_arbol_changelist",
    "admin:censo_arbol_add",
    "admin:censo_lotecarga_changelist",
    "admin:censo_arbolenpapelera_changelist",
    "admin:censo_sector_changelist",
]


def foto_de_la_base():
    """Todo lo que guarda el censo, con su historial, para comprobar que nada cambió."""
    return (
        list(Arbol.todos.order_by("codigo").values()),
        list(Sector.objects.order_by("id").values("id", "nombre", "fuente")),
        Arbol.history.count(),
        Sector.history.count(),
    )


def test_sin_sesion_no_se_entra_al_panel(instalacion_con_origen):
    anonimo = Client()
    acceso = reverse("admin:login")
    assert acceso.startswith(f"/{settings.ADMIN_RUTA}")
    antes = foto_de_la_base()

    for pagina in PAGINAS_DEL_PANEL:
        respuesta = anonimo.get(reverse(pagina))
        assert respuesta.status_code == 302, pagina
        assert respuesta["Location"].startswith(acceso), pagina
    escritura = anonimo.post(reverse("admin:censo_arbol_add"), CUERPO_DE_ESCRITURA)

    assert escritura.status_code == 302 and escritura["Location"].startswith(acceso)
    assert foto_de_la_base() == antes


def test_el_editor_no_elimina_en_definitiva_y_el_administrador_si(
    instalacion_con_origen, cliente_administrador, cliente_editor, usuario_administrador
):
    alta_en_el_panel(cliente_administrador, CODIGO, demo="", co2_simulado="")
    arbol = Arbol.objects.get(codigo=CODIGO)
    cliente_editor.post(
        reverse("admin:censo_arbol_delete", args=[arbol.pk]),
        {"post": "yes", CAMPO_MOTIVO_ELIMINACION: MOTIVO},
    )
    assert Arbol.todos.get(codigo=CODIGO).eliminado_en is not None
    lista = reverse("admin:censo_arbolenpapelera_changelist")
    seleccion = {"action": "delete_selected", "_selected_action": [arbol.pk], "post": "yes"}

    # el Editor ve la papelera pero no puede eliminar: ni la acción, ni la pantalla, ni el POST
    pagina = cliente_editor.get(lista)
    assert "delete_selected" not in dict(pagina.context["action_form"].fields["action"].choices)
    ruta_definitiva = reverse("admin:censo_arbolenpapelera_delete", args=[arbol.pk])
    assert cliente_editor.get(ruta_definitiva).status_code == 403
    assert cliente_editor.post(ruta_definitiva, {"post": "yes"}).status_code == 403
    cliente_editor.post(lista, seleccion)
    assert Arbol.todos.filter(codigo=CODIGO).exists()

    # el Administrador sí, y el historial lo recuerda
    cliente_administrador.post(lista, seleccion)

    assert not Arbol.todos.filter(codigo=CODIGO).exists()
    ultima = Arbol.history.filter(codigo=CODIGO).first()
    assert (ultima.history_type, ultima.history_user) == ("-", usuario_administrador)


def test_la_api_rechaza_todo_lo_que_no_sea_lectura(
    instalacion_con_origen, cliente_administrador, cliente_api
):
    alta_en_el_panel(cliente_administrador, CODIGO)
    rutas = [
        reverse("salud"),
        reverse("sectores"),
        reverse("arboles-de-sector", kwargs={"sector_id": 1}),
        reverse("arbol", kwargs={"codigo": CODIGO}),
    ]
    assert all(ruta.startswith(f"/{PREFIJO_API}") for ruta in rutas)
    assert ruta_api("sectores") in rutas
    antes = foto_de_la_base()

    for ruta in rutas:
        assert cliente_api.get(ruta).status_code == 200, ruta
        for metodo in METODOS_DE_ESCRITURA:
            respuesta = getattr(cliente_api, metodo)(ruta, CUERPO_DE_ESCRITURA, format="json")
            assert respuesta.status_code in RECHAZOS_DE_LA_API, f"{metodo.upper()} {ruta}"

    assert foto_de_la_base() == antes
    assert cartilla(cliente_api, CODIGO).status_code == 200
