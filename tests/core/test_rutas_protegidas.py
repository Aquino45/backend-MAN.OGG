"""Protección de rutas: parámetros raros, errores sin detalles y listas del panel con tope."""

import json
from unittest import mock
from urllib.parse import quote

import pytest
from django.conf import settings as ajustes
from django.contrib import admin
from django.test import Client

from apps.core.excepciones import DETALLE_ERROR_INTERNO, DETALLE_NO_ENCONTRADO
from config.constantes.general import PREFIJO_API
from config.constantes.panel import PAGINA_ADMIN
from config.constantes.seguridad import RUTA_ADMIN_POR_DEFECTO, TOPE_MOSTRAR_TODO_ADMIN

MENSAJE_SECRETO = "contrasena-de-la-base-xyz"
HUELLAS_INTERNAS = ("Traceback", "/app/", "apps.", "site-packages", MENSAJE_SECRETO, ".py")
SECTORES_RAROS = ["0", "99999999999999999999", "-1", "1.5", "abc"]
CODIGOS_RAROS = {
    "mal formado": "no-es-un-codigo",
    "byte nulo": quote("S01-A001\x00"),
    "larguisimo": "A" * 500,
}


def _sin_detalles_internos(texto):
    for huella in HUELLAS_INTERNAS:
        assert huella not in texto


@pytest.mark.django_db
@pytest.mark.parametrize("sector", SECTORES_RAROS)
def test_un_sector_raro_da_404_con_detail(cliente_api, sector):
    respuesta = cliente_api.get(f"/{PREFIJO_API}sectores/{sector}/arboles")

    assert respuesta.status_code == 404
    assert respuesta.json() == {"detail": DETALLE_NO_ENCONTRADO}


@pytest.mark.django_db
@pytest.mark.parametrize("codigo", CODIGOS_RAROS.values(), ids=CODIGOS_RAROS.keys())
def test_un_codigo_raro_da_404_con_detail(cliente_api, codigo):
    respuesta = cliente_api.get(f"/{PREFIJO_API}arboles/{codigo}")

    assert respuesta.status_code == 404
    assert respuesta.json() == {"detail": DETALLE_NO_ENCONTRADO}


def test_el_admin_no_esta_en_la_ruta_por_defecto():
    assert ajustes.ADMIN_RUTA != RUTA_ADMIN_POR_DEFECTO
    assert Client().get(f"/{RUTA_ADMIN_POR_DEFECTO}").status_code == 404


def test_el_env_example_no_deja_admin_por_defecto():
    from pathlib import Path

    lineas = (Path(__file__).resolve().parents[2] / ".env.example").read_text().splitlines()
    ruta = next(linea.split("=", 1)[1] for linea in lineas if linea.startswith("ADMIN_RUTA="))

    assert ruta.strip() != RUTA_ADMIN_POR_DEFECTO


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ruta",
    [f"/{PREFIJO_API}no-existe", "/nada"],
    ids=["api", "raiz"],
)
def test_un_404_sin_debug_no_muestra_detalles(settings, ruta):
    settings.DEBUG = False

    respuesta = Client().get(ruta)

    assert respuesta.status_code == 404
    assert json.loads(respuesta.content) == {"detail": DETALLE_NO_ENCONTRADO}
    _sin_detalles_internos(respuesta.content.decode())


@pytest.mark.django_db
def test_un_404_del_panel_sin_debug_no_muestra_detalles(settings, admin_client):
    settings.DEBUG = False

    respuesta = admin_client.get(f"/{ajustes.ADMIN_RUTA}no/existe/")

    assert respuesta.status_code == 404
    assert json.loads(respuesta.content) == {"detail": DETALLE_NO_ENCONTRADO}
    _sin_detalles_internos(respuesta.content.decode())


@pytest.mark.django_db
def test_un_500_de_la_api_sin_debug_no_muestra_detalles(settings, cliente_api, url_salud):
    settings.DEBUG = False
    cliente_api.raise_request_exception = False

    with mock.patch(
        "rest_framework.views.APIView.initial", side_effect=RuntimeError(MENSAJE_SECRETO)
    ):
        respuesta = cliente_api.get(url_salud)

    assert respuesta.status_code == 500
    assert respuesta.json() == {"detail": DETALLE_ERROR_INTERNO}
    _sin_detalles_internos(respuesta.content.decode())


@pytest.mark.django_db
def test_un_500_del_panel_sin_debug_no_muestra_detalles(settings):
    settings.DEBUG = False

    with mock.patch(
        "django.views.generic.base.View.dispatch", side_effect=RuntimeError(MENSAJE_SECRETO)
    ):
        respuesta = Client(raise_request_exception=False).get(f"/{ajustes.ADMIN_RUTA}login/")

    assert respuesta.status_code == 500
    assert json.loads(respuesta.content) == {"detail": DETALLE_ERROR_INTERNO}
    _sin_detalles_internos(respuesta.content.decode())


SIN_PAGINA_PROPIA = {
    "Sector": "SectorAdmin no declara list_per_page y usa los 100 por defecto de Django; "
    "arreglarlo exige tocar apps/censo/admin/ (fuera de este ticket)."
}
"""Modelos cuyo administrador aún no cumple; si alguno se arregla, el xfail estricto avisa."""


def _administradores_del_censo():
    casos = []
    for modelo, administrador in admin.site._registry.items():
        if modelo._meta.app_label != "censo":
            continue
        marcas = []
        if modelo.__name__ in SIN_PAGINA_PROPIA:
            marcas.append(pytest.mark.xfail(strict=True, reason=SIN_PAGINA_PROPIA[modelo.__name__]))
        casos.append(pytest.param(modelo.__name__, administrador, marks=marcas, id=modelo.__name__))
    return casos


@pytest.mark.parametrize(("nombre", "administrador"), _administradores_del_censo())
def test_las_listas_del_panel_tienen_pagina_y_tope(nombre, administrador):
    assert administrador.list_per_page == PAGINA_ADMIN
    assert administrador.list_max_show_all <= TOPE_MOSTRAR_TODO_ADMIN
