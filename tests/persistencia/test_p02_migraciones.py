"""P-02 · Migraciones: de cero hasta la última sin errores, y sin perder filas por el camino.

Cubre RNF-09 (nada se pierde al actualizar el sistema) y RNF-04 (los datos siguen siendo los
mismos después de migrar).

Corre sobre una base desechable que el propio test crea y borra, también si falla:

    docker compose run --rm --no-deps -e POSTGRES_DB=prueba_migraciones api \\
        pytest -m persistencia tests/persistencia/test_p02_migraciones.py

Sin ese `POSTGRES_DB=prueba_…` se salta: nunca migra la base real.
"""

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from tests.censo.test_migracion_especies import (
    ANTES,
    _sembrar_arbol,
    _sembrar_catalogo,
    _sembrar_ficha,
    _sembrar_historial,
)
from tests.persistencia.bases import (
    borrar_base,
    conteos_por_tabla,
    crear_base,
    es_base_de_prueba,
)

pytestmark = pytest.mark.persistencia

COMO_CORRERLA = (
    "P-02 se corre sobre una base desechable: docker compose run --rm --no-deps "
    "-e POSTGRES_DB=prueba_migraciones api pytest -m persistencia "
    "tests/persistencia/test_p02_migraciones.py"
)

TABLAS_QUE_SE_FUNDEN = {
    "censo_fichaespecie": "censo_especie",
    "censo_historicalfichaespecie": "censo_historicalespecie",
}
"""Tablas que una migración quita porque sus filas pasan a otra: `{la que se va: a dónde}`."""

ARBOLES_VIEJOS = (
    ("S01-A001", {"nombre_cientifico": "Schinus molle", "nombre_comun": "Molle"}),
    ("S01-A002", {"nombre_cientifico": "Prosopis pallida", "estado_general": "Bueno"}),
    ("S01-A003", {"nombre_comun": "Sin identificar", "origen": "Nativa"}),
)
"""Árboles sintéticos con el esquema viejo (textos sueltos), antes de pasar a tablas propias."""


@pytest.fixture
def base_vacia(django_db_blocker):
    """Una base desechable recién creada; se borra al terminar, también si el test falla."""
    if not es_base_de_prueba():
        pytest.skip(COMO_CORRERLA)
    with django_db_blocker.unblock():
        borrar_base()
        crear_base()
        try:
            yield
        finally:
            borrar_base()


def _migrar_a(objetivo):
    MigrationExecutor(connection).migrate(objetivo)
    return MigrationExecutor(connection).loader.project_state(objetivo).apps


def _ultimas():
    return MigrationExecutor(connection).loader.graph.leaf_nodes()


def test_de_cero_hasta_la_ultima_sin_errores(base_vacia):
    call_command("migrate", verbosity=0)

    ejecutor = MigrationExecutor(connection)
    tablas = set(connection.introspection.table_names())
    assert ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes()) == []
    for modelo in apps.get_models():
        if modelo._meta.managed:
            assert modelo._meta.db_table in tablas, modelo._meta.label


def test_migrar_una_base_con_datos_no_pierde_ninguna_fila(base_vacia):
    connection.prepare_database()  # activa PostGIS, como hace `migrate` antes de empezar
    apps_viejas = _migrar_a(ANTES)
    _sembrar_catalogo(apps_viejas)
    _sembrar_ficha(apps_viejas, "Schinus molle", "Molle", publicada=True)
    for codigo, textos in ARBOLES_VIEJOS:
        arbol = _sembrar_arbol(apps_viejas, codigo, **textos)
        _sembrar_historial(apps_viejas, arbol)
    antes = conteos_por_tabla()

    _migrar_a(_ultimas())

    despues = conteos_por_tabla()
    assert antes["censo_arbol"] == len(ARBOLES_VIEJOS)
    for tabla, filas in antes.items():
        destino = TABLAS_QUE_SE_FUNDEN.get(tabla, tabla)
        assert destino in despues, f"{tabla} desapareció y no está entre las que se funden"
        assert despues[destino] >= filas, (
            f"{tabla}: {filas} filas antes, {despues[destino]} después"
        )
