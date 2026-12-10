"""P-01 · Respaldo y restauración: la copia restaurada es igual a la base de origen.

Cubre RNF-09 (nada se pierde: todo cambio y todo dato se puede recuperar) y RNF-04 (los datos
restaurados son los mismos, sin inventar ni perder ninguno).

Lo maneja `tests/persistencia/p01_respaldo_y_restauracion.sh`, porque el respaldo se hace con
el `pg_dump` del contenedor de la base: siembra una base desechable, la respalda con
`scripts/respaldar_bd.sh`, la restaura en otra con `scripts/restaurar_bd.sh` y pide comparar.
"""

import os

import pytest

from tests.persistencia.bases import (
    borrar_base,
    crear_base,
    foto,
    saltar_si_no_es_la_fase,
    sembrar,
    usar_base,
)

pytestmark = pytest.mark.persistencia

COMO_CORRERLA = "P-01 se corre con: bash tests/persistencia/p01_respaldo_y_restauracion.sh"
FASE_SEMBRAR = "p01-sembrar"
FASE_COMPARAR = "p01-comparar"
VARIABLE_BASE_COPIA = "PERSISTENCIA_BASE_COPIA"


def test_sembrar_la_base_de_origen(django_db_blocker, tmp_path):
    saltar_si_no_es_la_fase(FASE_SEMBRAR, COMO_CORRERLA)
    with django_db_blocker.unblock():
        borrar_base()
        crear_base()
        sembrar(tmp_path)

        conteos = foto()["conteos"]

    assert conteos["censo_arbol"] > 0
    assert conteos["censo_historicalarbol"] > 0


def test_la_copia_restaurada_es_igual_a_la_base_de_origen(django_db_blocker):
    saltar_si_no_es_la_fase(FASE_COMPARAR, COMO_CORRERLA)
    with django_db_blocker.unblock():
        origen = foto()
        with usar_base(os.environ[VARIABLE_BASE_COPIA]):
            copia = foto()

    assert origen["conteos"]["censo_arbol"] > 0
    assert copia["conteos"] == origen["conteos"]
    assert copia["respuestas"] == origen["respuestas"]
