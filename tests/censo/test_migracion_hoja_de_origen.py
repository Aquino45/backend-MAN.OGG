"""Migración 0020: la hoja de origen de lo ya cargado se saca de la `fuente` (sin inventar)."""

import pytest
from django.contrib.gis.geos import Polygon
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from config.constantes.general import SRID_UTM_CENSO

ANTES = [("censo", "0019_arbol_muerto_y_hoja_de_origen")]
DESPUES = [("censo", "0020_hoja_de_origen_desde_la_fuente")]


def _migrar_a(objetivo):
    ejecutor = MigrationExecutor(connection)
    ejecutor.migrate(objetivo)
    return MigrationExecutor(connection).loader.project_state(objetivo).apps


@pytest.fixture
def esquema_viejo(db):
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    apps_viejas = _migrar_a(ANTES)
    yield apps_viejas
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    _migrar_a(MigrationExecutor(connection).loader.graph.leaf_nodes())


def _arbol(apps, codigo, fuente, **extra):
    Sector = apps.get_model("censo", "Sector")
    Arbol = apps.get_model("censo", "Arbol")
    cuadrado = Polygon.from_bbox((300000, 8673000, 300100, 8673100))
    cuadrado.srid = SRID_UTM_CENSO
    sector, _ = Sector.objects.get_or_create(
        id=1, defaults={"nombre": "Sector 1", "geom": cuadrado, "fuente": "Prueba"}
    )
    return Arbol.objects.create(codigo=codigo, sector=sector, fuente=fuente, **extra)


def test_la_hoja_sale_de_la_fuente_y_lo_demas_queda_igual(esquema_viejo):
    _arbol(esquema_viejo, "S01-A001", "Brigada A, hoja MUERTOS de CENSO ZONA 1.xlsx, fila 7")
    _arbol(esquema_viejo, "S01-A002", "hoja Palma real de CENSO ZONA 1.xlsx, fila 3")
    _arbol(esquema_viejo, "S01-A003", "Levantamiento de campo sin planilla")
    _arbol(esquema_viejo, "S01-A004", "hoja Molle de CENSO ZONA 1.xlsx, fila 9", hoja_origen="Otra")

    apps_nuevas = _migrar_a(DESPUES)

    Arbol = apps_nuevas.get_model("censo", "Arbol")
    hojas = dict(Arbol.objects.values_list("codigo", "hoja_origen"))
    assert hojas == {
        "S01-A001": "MUERTOS",
        "S01-A002": "Palma real",
        "S01-A003": None,
        "S01-A004": "Otra",
    }
