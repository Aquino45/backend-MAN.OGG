"""El listado para placas: solo admin, por sector y rango, con los no publicados."""

import importlib.util
from pathlib import Path

import pytest

from apps.censo.models import Arbol
from apps.censo.servicios import papelera
from apps.core.sesion_admin import crear_token
from config.constantes.calidad import ESTADO_REGISTRO_PUBLICADO
from config.constantes.general import PREFIJO_API
from tests.censo.conftest import FUENTE_PANEL, arbol_evaluado

pytestmark = pytest.mark.django_db

RUTA_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validar_contrato.py"


def _errores_de_contrato(documento):
    especificacion = importlib.util.spec_from_file_location("validar_contrato", RUTA_SCRIPT)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    contrato = modulo.cargar_contrato()
    validador = modulo.validador_de_schema(contrato, "ArbolesParaPlacas")
    return list(validador.iter_errors(documento))


def _ruta(sector_id=1):
    return f"/{PREFIJO_API}admin/sectores/{sector_id}/arboles"


@pytest.fixture
def pedir(cliente_api, usuario_editor):
    token, _ = crear_token(usuario_editor)

    def pedido(sector_id=1, **consulta):
        return cliente_api.get(_ruta(sector_id), consulta, HTTP_AUTHORIZATION=f"Bearer {token}")

    return pedido


def _codigos(respuesta):
    assert respuesta.status_code == 200, respuesta.content
    return [arbol["codigo"] for arbol in respuesta.json()["arboles"]]


@pytest.fixture
def censo(sectores, especie_molle, usuario_administrador):
    """Publicado, sin ubicar, muerto, en la papelera, sin letra y uno de otro sector."""
    arbol_evaluado("S01-A001", fuente=FUENTE_PANEL)
    arbol_evaluado("S01-A002", fuente=FUENTE_PANEL, ubicacion=None)
    arbol_evaluado("S01-A003", fuente=FUENTE_PANEL)
    Arbol.objects.filter(codigo="S01-A003").update(es_muerto=True)
    borrado = arbol_evaluado("S01-A004", fuente=FUENTE_PANEL)
    papelera.mover_a_papelera(borrado, usuario_administrador, "Prueba de placas")
    arbol_evaluado("S01-A010", fuente=FUENTE_PANEL)
    arbol_evaluado("S01-262", fuente=FUENTE_PANEL)
    arbol_evaluado("S02-A001", sector_id=2, fuente=FUENTE_PANEL)


def test_trae_publicados_y_no_publicados_sin_muertos_ni_papelera(censo, pedir):
    respuesta = pedir()

    assert _codigos(respuesta) == ["S01-262", "S01-A001", "S01-A002", "S01-A010"]
    por_codigo = {arbol["codigo"]: arbol for arbol in respuesta.json()["arboles"]}
    assert por_codigo["S01-A001"] == {
        "codigo": "S01-A001",
        "nombre_comun": "Molle",
        "estado": ESTADO_REGISTRO_PUBLICADO,
        "sin_ubicacion": False,
    }
    assert por_codigo["S01-A002"]["estado"] == "en_revision"
    assert por_codigo["S01-A002"]["sin_ubicacion"] is True
    assert "no-store" in respuesta["Cache-Control"]
    assert _errores_de_contrato(respuesta.json()) == []


def test_el_nombre_sale_de_la_planilla_si_no_hay_especie(censo, pedir):
    Arbol.objects.filter(codigo="S01-A001").update(
        especie=None, valores_originales={"nombre_comun": "Árbol del patio"}
    )
    Arbol.objects.filter(codigo="S01-A002").update(especie=None, valores_originales={})

    nombres = {a["codigo"]: a["nombre_comun"] for a in pedir().json()["arboles"]}

    assert nombres["S01-A001"] == "Árbol del patio"
    assert nombres["S01-A002"] is None


@pytest.mark.parametrize(
    ("desde", "hasta", "esperados"),
    [
        ("A001", "A002", ["S01-A001", "S01-A002"]),
        ("a2", "a10", ["S01-A002", "S01-A010"]),
        ("262", "262", ["S01-262"]),
        ("1", "999", ["S01-262"]),
        ("A500", "A600", []),
    ],
)
def test_el_rango_limita_los_codigos(censo, pedir, desde, hasta, esperados):
    assert _codigos(pedir(desde=desde, hasta=hasta)) == esperados


@pytest.mark.parametrize(
    "consulta",
    [
        {"desde": "A001"},
        {"hasta": "A001"},
        {"desde": "", "hasta": ""},
        {"desde": "A010", "hasta": "A001"},
        {"desde": "A001", "hasta": "B001"},
        {"desde": "A001", "hasta": "002"},
        {"desde": "A0001", "hasta": "A002"},
        {"desde": "S01-A001", "hasta": "A002"},
        {"desde": "A001\n", "hasta": "A002"},
    ],
)
def test_un_rango_mal_escrito_es_400(censo, pedir, consulta):
    respuesta = pedir(**consulta)

    assert respuesta.status_code == 400
    assert list(respuesta.json()) == ["detail"]


@pytest.mark.parametrize("sector_id", [99, 99999999999999999999])
def test_un_sector_que_no_existe_es_404(censo, pedir, sector_id):
    assert pedir(sector_id).status_code == 404


@pytest.mark.parametrize("encabezado", ["", "Bearer no-es-un-token", "Bearer a b"])
def test_sin_token_valido_es_401(censo, cliente_api, encabezado):
    respuesta = cliente_api.get(_ruta(), HTTP_AUTHORIZATION=encabezado)

    assert respuesta.status_code == 401
    assert list(respuesta.json()) == ["detail"]
    assert respuesta["WWW-Authenticate"] == "Bearer"


def test_una_sesion_del_panel_no_sirve_como_token(censo, cliente_api, usuario_administrador):
    cliente_api.force_login(usuario_administrador)

    assert cliente_api.get(_ruta()).status_code == 401


def test_un_token_de_una_cuenta_sin_permiso_es_403(censo, cliente_api, django_user_model):
    cuenta = django_user_model.objects.create_user("sin_permiso", is_staff=True)
    token, _ = crear_token(cuenta)

    respuesta = cliente_api.get(_ruta(), HTTP_AUTHORIZATION=f"Bearer {token}")

    assert respuesta.status_code == 403


def test_escribir_es_405(censo, cliente_api):
    assert cliente_api.post(_ruta(), {}).status_code == 405


def test_la_api_publica_sigue_sin_ver_los_no_publicados(censo, cliente_api):
    assert cliente_api.get(f"/{PREFIJO_API}arboles/S01-A002").status_code == 404


def test_el_front_puede_mandar_el_token_desde_su_origen(cliente_api, settings):
    origen = "https://front.prueba.invalid"
    settings.CORS_ALLOWED_ORIGINS = [origen]

    respuesta = cliente_api.options(
        _ruta(),
        HTTP_ORIGIN=origen,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization",
    )

    assert respuesta.status_code == 200
    assert respuesta["Access-Control-Allow-Origin"] == origen
    assert "authorization" in respuesta["Access-Control-Allow-Headers"]
