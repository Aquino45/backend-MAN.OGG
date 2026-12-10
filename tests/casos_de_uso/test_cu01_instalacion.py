"""CU-01 · Instalación desde cero: migrar, sectores, cápsulas y planilla de campo.

Cubre: RF-01, RF-03, RF-12, RF-18, RF-21, RNF-04, RNF-09

La persona instala una base vacía por los comandos y la API pública responde con los conteos que
traen los archivos de `datos/` y la planilla de prueba. Aquí «migrar» comprueba que no queda
nada pendiente; la migración de cero hasta la última sobre una base recién creada la prueba
`tests/persistencia/test_p02_migraciones.py`.
"""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.censo.models import Arbol, AyudaCampo, Especie, Sector, ValorCatalogo
from tests.casos_de_uso.ayudas import (
    RUTA_CAPSULAS,
    RUTA_SECTORES,
    arboles_publicos_de,
    cartilla,
    codigos_publicos,
    crear_planilla,
    fila_buena,
    leer_json,
    sectores_publicos,
    totales_por_sector,
)

pytestmark = pytest.mark.django_db

CODIGOS_DE_PLANILLA = ["S01-A001", "S01-A002", "S01-A003"]


def migraciones_pendientes():
    ejecutor = MigrationExecutor(connection)
    return ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes())


def correr(comando, *argumentos):
    salida = StringIO()
    call_command(comando, *map(str, argumentos), stdout=salida)
    return salida.getvalue()


def test_instalar_desde_cero_deja_la_api_con_los_conteos_de_los_archivos(cliente_api, tmp_path):
    # 1. migrar: la base de pruebas ya está al día y el comando no deja nada pendiente
    assert migraciones_pendientes() == []
    call_command("migrate", interactive=False, verbosity=0)
    assert migraciones_pendientes() == []
    assert Arbol.todos.count() == 0
    assert sectores_publicos(cliente_api) == []

    # 2. sectores: los del GeoJSON
    sectores_del_archivo = leer_json(RUTA_SECTORES)["features"]
    correr("importar_sectores", RUTA_SECTORES)
    assert Sector.objects.count() == len(sectores_del_archivo)
    assert {s["id"] for s in sectores_publicos(cliente_api)} == {
        rasgo["properties"]["id"] for rasgo in sectores_del_archivo
    }

    # 3. cápsulas: las tres listas del archivo
    capsulas = leer_json(RUTA_CAPSULAS)
    correr("cargar_capsulas", RUTA_CAPSULAS)
    assert AyudaCampo.objects.count() == len(capsulas["ayuda_campos"])
    assert ValorCatalogo.objects.count() == len(capsulas["valores"])
    assert Especie.objects.count() == len(capsulas["fichas_especie"])

    # 4. una planilla sintética con árboles de campo del sector 1
    punto = Sector.objects.get(id=1).geom.point_on_surface
    filas = [fila_buena((punto.x, punto.y), c, i) for i, c in enumerate(CODIGOS_DE_PLANILLA, 1)]
    ruta = crear_planilla(tmp_path / "instalacion.xlsx", filas)
    salida = correr("importar_planilla", ruta)
    assert f"Árboles creados: {len(CODIGOS_DE_PLANILLA)}" in salida
    assert codigos_publicos(cliente_api) == CODIGOS_DE_PLANILLA

    # 5. lo que ve el público
    esperados = {rasgo["properties"]["id"]: 0 for rasgo in sectores_del_archivo}
    esperados[1] = len(CODIGOS_DE_PLANILLA)
    assert totales_por_sector(cliente_api) == esperados
    for sector_id, total in esperados.items():
        arboles = arboles_publicos_de(cliente_api, sector_id)
        assert len(arboles) == total
        assert all(a["properties"]["sector"] == sector_id for a in arboles)
    real = cartilla(cliente_api, CODIGOS_DE_PLANILLA[0]).json()
    assert real["fuente"] and "demo" not in real
    assert Arbol.objects.count() == len(CODIGOS_DE_PLANILLA)
