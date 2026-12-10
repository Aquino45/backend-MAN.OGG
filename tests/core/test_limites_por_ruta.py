"""Límite de pedidos por tipo de ruta: «lista» y «detalle» cuentan por separado."""

import importlib.util
import os
from pathlib import Path

import pytest
from django.conf import settings as ajustes
from django.core.cache import cache
from django.urls import resolve
from rest_framework.request import Request

from apps.core.seguridad import LimiteAnonimo, LimitePorTipoDeRuta
from config.constantes.general import PREFIJO_API
from config.constantes.seguridad import AMBITO_LIMITE_DETALLE, AMBITO_LIMITE_LISTA

RUTA_SETTINGS = Path(__file__).resolve().parents[2] / "config" / "settings.py"
TASA_ALTA = "1000/min"
TASA_BAJA = "2/min"


@pytest.fixture(autouse=True)
def cache_limpia():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def tasas(monkeypatch):
    """Cambia las tasas del límite por ruta; devuelve una función `(lista, detalle)`."""

    def fijar(lista, detalle):
        monkeypatch.setattr(
            LimitePorTipoDeRuta,
            "THROTTLE_RATES",
            {AMBITO_LIMITE_LISTA: lista, AMBITO_LIMITE_DETALLE: detalle},
        )

    return fijar


def _cargar_settings_nuevo():
    especificacion = importlib.util.spec_from_file_location("settings_de_prueba", RUTA_SETTINGS)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


def test_la_clase_esta_entre_las_del_throttling():
    clases = ajustes.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]

    assert "apps.core.seguridad.LimiteAnonimo" in clases
    assert "apps.core.seguridad.LimitePorTipoDeRuta" in clases


def test_las_tasas_valen_lo_del_anonimo_si_no_se_definen(monkeypatch):
    monkeypatch.delenv("API_LIMITE_LISTA", raising=False)
    monkeypatch.delenv("API_LIMITE_DETALLE", raising=False)

    tasas = _cargar_settings_nuevo().REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

    assert tasas[AMBITO_LIMITE_LISTA] == os.environ["API_LIMITE_ANONIMO"]
    assert tasas[AMBITO_LIMITE_DETALLE] == os.environ["API_LIMITE_ANONIMO"]


def test_las_tasas_salen_del_entorno(monkeypatch):
    monkeypatch.setenv("API_LIMITE_LISTA", "7/min")
    monkeypatch.setenv("API_LIMITE_DETALLE", "9/hour")

    tasas = _cargar_settings_nuevo().REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

    assert tasas[AMBITO_LIMITE_LISTA] == "7/min"
    assert tasas[AMBITO_LIMITE_DETALLE] == "9/hour"


@pytest.mark.parametrize(
    ("ruta", "ambito"),
    [
        ("sectores", AMBITO_LIMITE_LISTA),
        ("sectores/1/arboles", AMBITO_LIMITE_LISTA),
        ("salud", AMBITO_LIMITE_LISTA),
        ("arboles/S01-A001", AMBITO_LIMITE_DETALLE),
    ],
)
def test_el_ambito_sale_de_la_ruta_resuelta(rf, ruta, ambito):
    peticion = rf.get(f"/{PREFIJO_API}{ruta}")
    peticion.resolver_match = resolve(peticion.path)
    limite = LimitePorTipoDeRuta()

    limite.allow_request(Request(peticion), None)

    assert limite.scope == ambito


def test_sin_ruta_resuelta_cuenta_como_lista(rf):
    limite = LimitePorTipoDeRuta()

    limite.allow_request(Request(rf.get("/")), None)

    assert limite.scope == AMBITO_LIMITE_LISTA


@pytest.mark.django_db
def test_pasado_el_limite_de_detalle_responde_429_y_las_listas_siguen(cliente_api, tasas):
    tasas(lista=TASA_ALTA, detalle=TASA_BAJA)
    detalle = f"/{PREFIJO_API}arboles/S01-A001"

    codigos = [cliente_api.get(detalle).status_code for _ in range(2)]
    tercera = cliente_api.get(detalle)
    lista = cliente_api.get(f"/{PREFIJO_API}sectores")

    assert codigos == [404, 404]
    assert tercera.status_code == 429
    assert list(tercera.json()) == ["detail"]
    assert lista.status_code == 200


@pytest.mark.django_db
def test_pasado_el_limite_de_lista_responde_429_y_el_detalle_sigue(cliente_api, tasas):
    tasas(lista=TASA_BAJA, detalle=TASA_ALTA)
    lista = f"/{PREFIJO_API}sectores"

    codigos = [cliente_api.get(lista).status_code for _ in range(2)]
    tercera = cliente_api.get(lista)
    detalle = cliente_api.get(f"/{PREFIJO_API}arboles/S01-A001")

    assert codigos == [200, 200]
    assert tercera.status_code == 429
    assert list(tercera.json()) == ["detail"]
    assert detalle.status_code == 404


def test_el_tope_general_sigue_siendo_el_del_anonimo():
    assert LimiteAnonimo.scope == "anonimo"
