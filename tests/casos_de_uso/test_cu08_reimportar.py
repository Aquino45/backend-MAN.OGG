"""CU-08 · Reimportar sectores, cápsulas y planilla no duplica nada.

Cubre: RF-01, RF-12, RF-15, RF-21, RNF-04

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
    RUTA_SECTORES,
    crear_planilla,
    fila_buena,
    foto_publica,
    leer_json,
)

pytestmark = pytest.mark.django_db

CODIGOS_DE_PLANILLA = ["S01-A001", "S01-A002", "S01-A003"]


def correr(comando, ruta):
    salida = StringIO()
    call_command(comando, str(ruta), stdout=salida)
    return salida.getvalue()


def instalar(ruta_planilla):
    """Los comandos de la instalación, en su orden; devuelve lo que dijo cada uno."""
    return {
        "importar_sectores": correr("importar_sectores", RUTA_SECTORES),
        "cargar_capsulas": correr("cargar_capsulas", RUTA_CAPSULAS),
        "importar_planilla": correr("importar_planilla", ruta_planilla),
    }


def conteos_por_tabla():
    """Cuántas filas tiene cada tabla del censo (sin los historiales)."""
    return {
        modelo._meta.label: modelo.objects.count()
        for modelo in apps.get_app_config("censo").get_models()
        if not modelo._meta.proxy and not modelo._meta.model_name.startswith("historical")
    }


def test_reimportar_sectores_y_planilla_no_duplica_nada(db, cliente_api, tmp_path):
    correr("importar_sectores", RUTA_SECTORES)
    punto = Sector.objects.get(id=1).geom.point_on_surface
    filas = [fila_buena((punto.x, punto.y), c, i) for i, c in enumerate(CODIGOS_DE_PLANILLA, 1)]
    ruta_planilla = crear_planilla(tmp_path / "reimportar.xlsx", filas)
    Sector.objects.all().delete()

    primera = instalar(ruta_planilla)
    conteos = conteos_por_tabla()
    identidades = sorted(Arbol.todos.values_list("codigo", "uid"))
    publico = foto_publica(cliente_api)
    sectores = leer_json(RUTA_SECTORES)["features"]
    assert f"Sectores creados: {len(sectores)}" in primera["importar_sectores"]
    assert f"Árboles creados: {len(CODIGOS_DE_PLANILLA)}" in primera["importar_planilla"]
    assert Sector.objects.count() == len(sectores)
    assert Arbol.todos.count() == len(CODIGOS_DE_PLANILLA)

    segunda = instalar(ruta_planilla)

    assert "Sectores creados: 0" in segunda["importar_sectores"]
    assert f"Sectores actualizados: {len(sectores)}" in segunda["importar_sectores"]
    assert "Árboles creados: 0" in segunda["importar_planilla"]
    assert f"Árboles actualizados: {len(CODIGOS_DE_PLANILLA)}" in segunda["importar_planilla"]
    assert conteos_por_tabla() == conteos
    assert sorted(Arbol.todos.values_list("codigo", "uid")) == identidades
    assert foto_publica(cliente_api) == publico
