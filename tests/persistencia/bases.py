"""Bases desechables de las pruebas de persistencia: solo `prueba_*`, nunca la base real.

Estas pruebas no usan la base de tests de pytest: trabajan sobre una base de PostgreSQL de
verdad, que se crea y se borra aquí. Para que nunca toquen la base real, el proceso entero se
corre con `POSTGRES_DB=prueba_…` y cada función comprueba el prefijo antes de tocar nada.
"""

import datetime
import os
from contextlib import contextmanager
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient

from apps.censo.models import Arbol, Sector
from apps.censo.servicios import papelera
from config.constantes.general import PREFIJO_API
from tests.censo.conftest import (
    MEDIDAS_FILA_COMPLETA,
    TEXTOS_FILA_COMPLETA,
    crear_planilla,
    fila,
)

PREFIJO_BASE_DE_PRUEBA = "prueba_"
"""Toda base que estas pruebas crean, usan o borran empieza así."""

VARIABLE_FASE = "PERSISTENCIA_FASE"
"""Qué paso de una prueba manejada desde fuera se pide correr (lo pone el script de la prueba)."""

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "datos"
SECTORES = DATOS / "sectores" / "sectores-utm18s-v0.geojson"
CAPSULAS = DATOS / "capsulas" / "capsulas-v0.json"
ARBOLES_DE_EJEMPLO = DATOS / "demo" / "arboles-demo-v0.json"
COMPLETAR_EJEMPLO = DATOS / "demo" / "completar-ejemplo-v1.json"

USUARIO_DE_PRUEBA = "persistencia"
MOTIVO_DE_PAPELERA = "Prueba de persistencia: árbol en la papelera"
ESTADOS_ESPERADOS = frozenset({200, 404})
"""La API solo puede responder esto en la foto; un 429 o un 500 la invalida."""


def nombre_de_la_base():
    return settings.DATABASES["default"]["NAME"]


def es_base_de_prueba(nombre=None):
    return (nombre or nombre_de_la_base()).startswith(PREFIJO_BASE_DE_PRUEBA)


def exigir_base_de_prueba(nombre=None):
    """Corta en seco si la base no es desechable: es la guarda de todo lo que escribe o borra."""
    nombre = nombre or nombre_de_la_base()
    if not es_base_de_prueba(nombre):
        raise RuntimeError(
            f"«{nombre}» no empieza con «{PREFIJO_BASE_DE_PRUEBA}»: las pruebas de persistencia "
            "solo tocan bases desechables."
        )
    return nombre


def saltar_si_no_es_la_fase(fase, como_correrla):
    """Estas pruebas solo corren cuando su script pide ese paso sobre una base desechable."""
    if os.environ.get(VARIABLE_FASE) != fase or not es_base_de_prueba():
        pytest.skip(como_correrla)


def crear_base():
    """Crea la base desechable configurada (vacía), desde la base de mantenimiento."""
    nombre = exigir_base_de_prueba()
    connection.close()
    with connection._nodb_cursor() as cursor:
        cursor.execute(f"CREATE DATABASE {connection.ops.quote_name(nombre)}")


def borrar_base(nombre=None):
    """Borra una base desechable, aunque tenga conexiones abiertas."""
    nombre = exigir_base_de_prueba(nombre)
    connection.close()
    with connection._nodb_cursor() as cursor:
        cursor.execute(f"DROP DATABASE IF EXISTS {connection.ops.quote_name(nombre)} WITH (FORCE)")


@contextmanager
def usar_base(nombre):
    """Apunta la conexión a otra base desechable mientras dura el bloque."""
    exigir_base_de_prueba(nombre)
    anterior = exigir_base_de_prueba()
    connection.close()
    connection.settings_dict["NAME"] = nombre
    try:
        yield
    finally:
        connection.close()
        connection.settings_dict["NAME"] = anterior


def sembrar(carpeta_temporal):
    """Instala y llena la base desechable como se hace de verdad, con datos que pueden ser públicos.

    Migra y carga los sectores, las cápsulas y los árboles de ejemplo del repo (`demo: true`), una
    planilla sintética de dos filas y un árbol en la papelera, para que haya filas en las tablas
    del censo, del historial y de usuarios.
    """
    exigir_base_de_prueba()
    call_command("migrate", verbosity=0)
    call_command("importar_sectores", str(SECTORES), verbosity=0)
    call_command("cargar_capsulas", str(CAPSULAS), verbosity=0)
    call_command("cargar_demo", str(ARBOLES_DE_EJEMPLO), verbosity=0)
    call_command("completar_ejemplo", str(COMPLETAR_EJEMPLO), verbosity=0)
    punto = Sector.objects.get(id=1).geom.point_on_surface
    planilla = crear_planilla(
        Path(carpeta_temporal) / "arb-prueba.xlsx",
        [
            fila(
                fecha_registro=datetime.datetime(2026, 10, 7),
                utm_este_m=punto.x,
                utm_norte_m=punto.y,
                **TEXTOS_FILA_COMPLETA,
                **MEDIDAS_FILA_COMPLETA,
            ),
            fila(nombre_comun="Molle"),
        ],
    )
    call_command("importar_planilla", str(planilla), verbosity=0)
    usuario = User.objects.create_user(USUARIO_DE_PRUEBA)
    papelera.mover_a_papelera(Arbol.objects.filter(demo=True).first(), usuario, MOTIVO_DE_PAPELERA)


def conteos_por_tabla():
    """Cuántas filas tiene cada tabla de la base, como `{tabla: filas}`."""
    exigir_base_de_prueba()
    conteos = {}
    with connection.cursor() as cursor:
        for tabla in sorted(connection.introspection.table_names(cursor)):
            cursor.execute(f"SELECT count(*) FROM {connection.ops.quote_name(tabla)}")
            conteos[tabla] = cursor.fetchone()[0]
    return conteos


def respuestas_de_la_api():
    """Lo que responde la API sobre la base: sectores, árboles de cada sector y cada cartilla."""
    exigir_base_de_prueba()
    rutas = [f"/{PREFIJO_API}sectores"]
    rutas += [f"/{PREFIJO_API}sectores/{sector_id}/arboles" for sector_id in _ids_de_sectores()]
    rutas += [f"/{PREFIJO_API}arboles/{codigo}" for codigo in _codigos_de_arboles()]
    cliente = APIClient()
    respuestas = {}
    for ruta in rutas:
        cache.clear()  # el límite de peticiones se cuenta en la caché: la foto no debe gastarlo
        respuesta = cliente.get(ruta)
        assert respuesta.status_code in ESTADOS_ESPERADOS, (ruta, respuesta.status_code)
        respuestas[ruta] = {"estado": respuesta.status_code, "cuerpo": respuesta.json()}
    return respuestas


def foto():
    """Todo lo que se compara entre dos bases o entre dos momentos de la misma."""
    return {"conteos": conteos_por_tabla(), "respuestas": respuestas_de_la_api()}


def _ids_de_sectores():
    return list(Sector.objects.order_by("id").values_list("id", flat=True))


def _codigos_de_arboles():
    return list(Arbol.todos.order_by("codigo").values_list("codigo", flat=True))
