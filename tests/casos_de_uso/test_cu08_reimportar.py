"""CU-08 · Reimportar sectores y árboles de ejemplo no duplica nada.

Cubre: RF-01, RF-13, RF-15, RF-21, RNF-04

Se instala una vez y se repiten los comandos de importación. Ni la base ni lo que ve el público
cambian: mismos conteos, mismos `uid` y las mismas respuestas de la API.
"""

from io import StringIO

import pytest
from django.apps import apps
from django.core.management import call_command

from apps.censo.models import Arbol, Sector
from tests.casos_de_uso.ayudas import (
    RUTA_CAPSULAS,
    RUTA_COMPLETAR,
    RUTA_DEMO,
    RUTA_SECTORES,
    foto_publica,
    leer_json,
)

pytestmark = pytest.mark.django_db


def correr(comando, ruta):
    salida = StringIO()
    call_command(comando, str(ruta), stdout=salida)
    return salida.getvalue()


def instalar():
    """Los comandos de la instalación, en su orden; devuelve lo que dijo cada uno."""
    return {
        "importar_sectores": correr("importar_sectores", RUTA_SECTORES),
        "cargar_capsulas": correr("cargar_capsulas", RUTA_CAPSULAS),
        "cargar_demo": correr("cargar_demo", RUTA_DEMO),
        "completar_ejemplo": correr("completar_ejemplo", RUTA_COMPLETAR),
    }


def conteos_por_tabla():
    """Cuántas filas tiene cada tabla del censo (sin los historiales)."""
    return {
        modelo._meta.label: modelo.objects.count()
        for modelo in apps.get_app_config("censo").get_models()
        if not modelo._meta.proxy and not modelo._meta.model_name.startswith("historical")
    }


def test_reimportar_sectores_y_ejemplos_no_duplica_nada(db, cliente_api):
    primera = instalar()
    conteos = conteos_por_tabla()
    identidades = sorted(Arbol.todos.values_list("codigo", "uid"))
    publico = foto_publica(cliente_api)
    ejemplos = leer_json(RUTA_DEMO)
    sectores = leer_json(RUTA_SECTORES)["features"]
    assert f"Sectores creados: {len(sectores)}" in primera["importar_sectores"]
    assert f"Árboles creados: {len(ejemplos)}" in primera["cargar_demo"]
    assert Sector.objects.count() == len(sectores) and Arbol.todos.count() == len(ejemplos)

    segunda = instalar()

    assert "Sectores creados: 0" in segunda["importar_sectores"]
    assert f"Sectores actualizados: {len(sectores)}" in segunda["importar_sectores"]
    assert "Árboles creados: 0" in segunda["cargar_demo"]
    assert f"Árboles actualizados: {len(ejemplos)}" in segunda["cargar_demo"]
    assert conteos_por_tabla() == conteos
    assert sorted(Arbol.todos.values_list("codigo", "uid")) == identidades
    assert foto_publica(cliente_api) == publico
