"""P-03 · Reinicio: los datos siguen ahí después de reiniciar el servicio de base de datos.

Cubre RNF-09 (nada se pierde) en lo que toca a la durabilidad: lo confirmado sobrevive a un
reinicio del servidor de PostgreSQL.

**Solo corre en el CI.** La maneja `tests/persistencia/p03_reinicio.sh`, que se niega a correr
en una PC porque reinicia el servicio `db`: siembra una base desechable y guarda su foto,
reinicia la base de datos, y pide comparar la foto nueva con la guardada.
"""

import json
import os
from pathlib import Path

import pytest

from tests.persistencia.bases import (
    borrar_base,
    crear_base,
    foto,
    saltar_si_no_es_la_fase,
    sembrar,
)

pytestmark = pytest.mark.persistencia

COMO_CORRERLA = "P-03 solo corre en el CI, con: bash tests/persistencia/p03_reinicio.sh"
FASE_ANTES = "p03-antes"
FASE_DESPUES = "p03-despues"
VARIABLE_CARPETA = "PERSISTENCIA_CARPETA"
ARCHIVO_DE_LA_FOTO = "foto-antes-del-reinicio.json"


def _archivo_de_la_foto():
    return Path(os.environ[VARIABLE_CARPETA]) / ARCHIVO_DE_LA_FOTO


def test_sembrar_y_guardar_la_foto_antes_del_reinicio(django_db_blocker, tmp_path):
    saltar_si_no_es_la_fase(FASE_ANTES, COMO_CORRERLA)
    with django_db_blocker.unblock():
        borrar_base()
        crear_base()
        sembrar(tmp_path)
        antes = foto()

    _archivo_de_la_foto().write_text(json.dumps(antes), encoding="utf-8")
    assert antes["conteos"]["censo_arbol"] > 0


def test_despues_del_reinicio_la_base_tiene_lo_mismo(django_db_blocker):
    saltar_si_no_es_la_fase(FASE_DESPUES, COMO_CORRERLA)
    antes = json.loads(_archivo_de_la_foto().read_text(encoding="utf-8"))
    with django_db_blocker.unblock():
        despues = json.loads(json.dumps(foto()))

    assert antes["conteos"]["censo_arbol"] > 0
    assert despues["conteos"] == antes["conteos"]
    assert despues["respuestas"] == antes["respuestas"]
