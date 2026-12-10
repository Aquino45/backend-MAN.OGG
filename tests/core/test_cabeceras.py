"""Cabeceras de seguridad de la API y del acceso al panel, y la política de contenido (CSP)."""

import importlib.util
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from django.conf import settings as ajustes

from config.constantes.mapa import ESRI_URL_MOSAICOS, OSM_URL_MOSAICOS
from config.constantes.seguridad import CDN_OPENLAYERS

RUTA_SETTINGS = Path(__file__).resolve().parents[2] / "config" / "settings.py"
CABECERA_CSP = "Content-Security-Policy"
CABECERA_CSP_INFORMA = "Content-Security-Policy-Report-Only"
UN_ANO_EN_SEGUNDOS = 365 * 24 * 60 * 60


def _origen(url):
    partes = urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}"


def _directivas(cabecera):
    """Pasa «a x y; b z» a {"a": ["x", "y"], "b": ["z"]}."""
    resultado = {}
    for bloque in cabecera.split(";"):
        palabras = bloque.split()
        if palabras:
            resultado[palabras[0]] = palabras[1:]
    return resultado


def _cargar_settings_nuevo():
    especificacion = importlib.util.spec_from_file_location("settings_de_prueba", RUTA_SETTINGS)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def pedidos(cliente_api, client, url_salud):
    """La API y el acceso del panel: las dos puertas públicas."""
    return {
        "api": lambda: cliente_api.get(url_salud, secure=True),
        "panel": lambda: client.get(f"/{ajustes.ADMIN_RUTA}login/", secure=True),
    }


@pytest.mark.django_db
@pytest.mark.parametrize("puerta", ["api", "panel"])
def test_cabeceras_basicas(pedidos, puerta):
    respuesta = pedidos[puerta]()

    assert respuesta["X-Content-Type-Options"] == "nosniff"
    assert respuesta["X-Frame-Options"] == "DENY"
    assert respuesta["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert respuesta["Cross-Origin-Opener-Policy"] == "same-origin"


@pytest.mark.django_db
@pytest.mark.parametrize("puerta", ["api", "panel"])
def test_hsts_con_subdominios_y_precarga(pedidos, settings, puerta):
    settings.SECURE_SSL_REDIRECT = False
    settings.SECURE_HSTS_SECONDS = UN_ANO_EN_SEGUNDOS
    settings.SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    settings.SECURE_HSTS_PRELOAD = True

    respuesta = pedidos[puerta]()

    hsts = respuesta["Strict-Transport-Security"]
    assert f"max-age={UN_ANO_EN_SEGUNDOS}" in hsts
    assert "includeSubDomains" in hsts
    assert "preload" in hsts


@pytest.mark.django_db
@pytest.mark.parametrize("puerta", ["api", "panel"])
def test_la_csp_sale_solo_informando_y_trae_los_mosaicos(pedidos, puerta):
    respuesta = pedidos[puerta]()

    assert CABECERA_CSP not in respuesta
    directivas = _directivas(respuesta[CABECERA_CSP_INFORMA])
    for url in (OSM_URL_MOSAICOS, ESRI_URL_MOSAICOS):
        assert _origen(url) in directivas["img-src"]
        assert _origen(url) in directivas["connect-src"]


@pytest.mark.django_db
def test_la_csp_deja_pasar_openlayers_y_cierra_lo_demas(client):
    respuesta = client.get(f"/{ajustes.ADMIN_RUTA}login/")

    directivas = _directivas(respuesta[CABECERA_CSP_INFORMA])
    assert directivas["default-src"] == ["'self'"]
    assert CDN_OPENLAYERS in directivas["script-src"]
    assert CDN_OPENLAYERS in directivas["style-src"]
    assert "'unsafe-eval'" in directivas["script-src"]  # Alpine.js de Unfold
    assert {"data:", "blob:", "'self'"} <= set(directivas["img-src"])
    assert directivas["font-src"] == ["'self'", "data:"]
    assert directivas["object-src"] == ["'none'"]
    assert directivas["base-uri"] == ["'self'"]
    assert directivas["form-action"] == ["'self'"]
    assert directivas["frame-ancestors"] == ["'none'"]
    assert "report-uri" not in directivas


@pytest.mark.django_db
def test_con_la_politica_obligatoria_sale_content_security_policy(client, settings):
    settings.CONTENT_SECURITY_POLICY = settings.CONTENT_SECURITY_POLICY_REPORT_ONLY
    settings.CONTENT_SECURITY_POLICY_REPORT_ONLY = None

    respuesta = client.get(f"/{ajustes.ADMIN_RUTA}login/")

    assert "default-src 'self'" in respuesta[CABECERA_CSP]
    assert CABECERA_CSP_INFORMA not in respuesta


def test_csp_obligatoria_por_entorno(monkeypatch):
    monkeypatch.setenv("DJANGO_CSP_OBLIGATORIA", "true")

    modulo = _cargar_settings_nuevo()

    assert modulo.CONTENT_SECURITY_POLICY["DIRECTIVES"]["default-src"]
    assert getattr(modulo, "CONTENT_SECURITY_POLICY_REPORT_ONLY", None) is None


def test_csp_informa_por_defecto(monkeypatch):
    monkeypatch.delenv("DJANGO_CSP_OBLIGATORIA", raising=False)

    modulo = _cargar_settings_nuevo()

    assert modulo.CONTENT_SECURITY_POLICY_REPORT_ONLY["DIRECTIVES"]["default-src"]
    assert getattr(modulo, "CONTENT_SECURITY_POLICY", None) is None


@pytest.mark.parametrize(("debug", "esperado"), [("false", True), ("true", False)])
@pytest.mark.parametrize("variable", ["HSTS_INCLUDE_SUBDOMAINS", "HSTS_PRELOAD"])
def test_hsts_extra_depende_de_debug_por_defecto(monkeypatch, debug, esperado, variable):
    monkeypatch.setenv("DJANGO_DEBUG", debug)
    monkeypatch.delenv(f"DJANGO_SECURE_{variable}", raising=False)

    modulo = _cargar_settings_nuevo()

    assert getattr(modulo, f"SECURE_{variable}") is esperado


@pytest.mark.parametrize("variable", ["HSTS_INCLUDE_SUBDOMAINS", "HSTS_PRELOAD"])
def test_hsts_extra_se_puede_forzar_por_entorno(monkeypatch, variable):
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.setenv(f"DJANGO_SECURE_{variable}", "false")

    modulo = _cargar_settings_nuevo()

    assert getattr(modulo, f"SECURE_{variable}") is False
