"""La API pública no entrega nada interno: ni campos fuera del contrato ni rutas fuera de él.

El contrato (`contrato/openapi.yaml`) es la lista blanca. Lo interno se saca de los modelos y de
su historial: todo campo que el contrato no nombra (el `id` numérico del árbol, quién lo borró,
el usuario de cada versión…) no puede aparecer como clave en ninguna respuesta.
"""

import importlib.util
from pathlib import Path

import pytest
from django.urls import get_resolver

from apps.censo.models import Arbol, Especie, Sector
from apps.censo.servicios import papelera
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION
from config.constantes.general import PREFIJO_API
from tests.censo.conftest import FUENTE_PANEL, arbol_evaluado

RUTA_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validar_contrato.py"
METODOS_HTTP = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
METODOS_DE_LECTURA = frozenset({"get"})
ESCRITURAS_PERMITIDAS = {"/admin/sesion": frozenset({"post"})}
"""El único `POST`: entrar como admin. No escribe datos del censo."""
MOTIVO = "Prueba de campos internos"
INTERNOS_QUE_TIENEN_QUE_ESTAR = frozenset(
    {"eliminado_por", "motivo_eliminacion", "history_user", "history_id", "sector_id"}
)
"""Nombres que de verdad son internos: si el cálculo no los incluye, el test está mal armado."""


def _contrato():
    especificacion = importlib.util.spec_from_file_location("validar_contrato", RUTA_SCRIPT)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo.cargar_contrato()


@pytest.fixture(scope="module")
def contrato():
    return _contrato()


def nombres_de_propiedades(nodo):
    """Todas las claves `properties` del contrato, a cualquier profundidad."""
    nombres = set()
    if isinstance(nodo, dict):
        nombres.update(nodo.get("properties", {}))
        for valor in nodo.values():
            nombres |= nombres_de_propiedades(valor)
    elif isinstance(nodo, list):
        for elemento in nodo:
            nombres |= nombres_de_propiedades(elemento)
    return nombres


def claves_de(respuesta):
    """Todas las claves de un JSON, a cualquier profundidad."""
    claves = set()
    if isinstance(respuesta, dict):
        claves.update(respuesta)
        for valor in respuesta.values():
            claves |= claves_de(valor)
    elif isinstance(respuesta, list):
        for elemento in respuesta:
            claves |= claves_de(elemento)
    return claves


def nombres_de_los_modelos():
    """Cada nombre de campo y de columna de los modelos que alimentan la API y de su historial."""
    nombres = {"pk"}
    for modelo in (Arbol, Sector, Especie, Arbol.history.model, Sector.history.model):
        for campo in modelo._meta.get_fields():
            nombres.add(campo.name)
            nombres.add(getattr(campo, "attname", campo.name))
    return nombres


@pytest.fixture
def api_con_datos(sectores, especie_molle, usuario_administrador):
    """Un árbol publicado, uno en revisión y uno en la papelera, con historial y con usuario."""
    arbol_evaluado("S01-A001", fuente=FUENTE_PANEL)
    en_revision = arbol_evaluado("S01-A002", fuente=FUENTE_PANEL, ubicacion=None)
    assert en_revision.estado_registro == ESTADO_REGISTRO_EN_REVISION
    borrado = arbol_evaluado("S01-A003", fuente=FUENTE_PANEL)
    papelera.mover_a_papelera(borrado, usuario_administrador, MOTIVO)
    return Arbol.todos.get(codigo="S01-A001")


@pytest.fixture
def respuestas(api_con_datos, cliente_api):
    rutas = [
        f"/{PREFIJO_API}salud",
        f"/{PREFIJO_API}sectores",
        f"/{PREFIJO_API}sectores/{api_con_datos.sector_id}/arboles",
        f"/{PREFIJO_API}arboles/{api_con_datos.codigo}",
    ]
    respuestas = {ruta: cliente_api.get(ruta) for ruta in rutas}
    assert {r.status_code for r in respuestas.values()} == {200}
    return {ruta: respuesta.json() for ruta, respuesta in respuestas.items()}


def test_lo_interno_se_calcula_de_los_modelos_y_no_esta_vacio(contrato):
    internos = nombres_de_los_modelos() - nombres_de_propiedades(contrato)

    assert INTERNOS_QUE_TIENEN_QUE_ESTAR <= internos


def test_el_recorrido_de_claves_ve_lo_que_esta_anidado():
    anidado = {"features": [{"properties": {"capsulas": [{"eliminado_por": 1}]}}]}

    assert "eliminado_por" in claves_de(anidado)


def test_ninguna_respuesta_trae_un_campo_interno(contrato, respuestas):
    internos = nombres_de_los_modelos() - nombres_de_propiedades(contrato)

    for ruta, cuerpo in respuestas.items():
        assert claves_de(cuerpo) & internos == set(), ruta


def test_ninguna_respuesta_trae_una_clave_que_el_contrato_no_nombra(contrato, respuestas):
    del_contrato = nombres_de_propiedades(contrato)

    for ruta, cuerpo in respuestas.items():
        assert claves_de(cuerpo) - del_contrato == set(), ruta


def test_el_arbol_se_identifica_por_su_codigo_y_su_uid_nunca_por_su_numero(
    api_con_datos, respuestas
):
    lista = respuestas[f"/{PREFIJO_API}sectores/{api_con_datos.sector_id}/arboles"]
    cartilla = respuestas[f"/{PREFIJO_API}arboles/{api_con_datos.codigo}"]

    assert [rasgo["id"] for rasgo in lista["features"]] == [api_con_datos.codigo]
    assert cartilla["uid"] == str(api_con_datos.uid)
    assert "id" not in cartilla


def test_el_usuario_que_borro_un_arbol_no_aparece_en_ninguna_respuesta(
    respuestas, usuario_administrador
):
    todo = str(respuestas)

    assert usuario_administrador.username not in todo
    assert MOTIVO not in todo


# --- inventario: las rutas de la API son las del contrato ------------------------------------


def rutas_de_la_api():
    """Las rutas que Django sirve bajo el prefijo de la API, escritas como en el contrato."""
    rutas = set()
    for patron in get_resolver().url_patterns:
        if str(patron.pattern) != PREFIJO_API:
            continue
        for ruta in patron.url_patterns:
            texto = str(ruta.pattern)
            for convertidor in ruta.pattern.converters:
                for tipo in ("int", "str", "slug", "uuid", "path"):
                    texto = texto.replace(f"<{tipo}:{convertidor}>", f"{{{convertidor}}}")
            rutas.add(f"/{texto}")
    return rutas


def test_las_rutas_de_la_api_son_exactamente_las_del_contrato(contrato):
    assert rutas_de_la_api() == set(contrato["paths"])


def test_el_contrato_solo_describe_lecturas_salvo_el_inicio_de_sesion(contrato):
    for ruta, operaciones in contrato["paths"].items():
        esperados = METODOS_DE_LECTURA | ESCRITURAS_PERMITIDAS.get(ruta, frozenset())
        assert METODOS_HTTP & set(operaciones) == esperados, ruta
