"""CU-02 · Carga de planilla desde el panel con filas inconsistentes: «Sí» revisa, «No» no toca.

Cubre: RF-12, RF-19, RNF-04, RNF-09

Una persona sube una planilla con registros vacíos, mal escritos y repetidos. Con «Sí» revisa y
elige qué conservar; con «No» la base queda igual y la pantalla dice qué no entró.
"""

import pytest

from apps.censo.models import Arbol, Sector
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from config.constantes.carga import PREFIJO_CAMPO_CARGA, PREFIJO_CONSERVAR_CARGA
from config.constantes.general import SRID_UTM_CENSO
from tests.casos_de_uso.ayudas import (
    cargar_lote,
    codigos_publicos,
    fila,
    fila_buena,
    foto_publica,
    planilla_en,
    ruta_lote,
)

pytestmark = pytest.mark.django_db

YA_REGISTRADO = "S01-A004"
NUEVO_LISTO = "S01-A001"
VACIO = "S01-A002"
INCONSISTENTES_NUEVOS = ["S01-A003", "S01-A006"]
REPETIDO = "S01-A005"
FUERA_DEL_SECTOR_M = 1000
"""Desplazamiento al este que saca el punto del sector 1: la fila queda inconsistente."""


@pytest.fixture
def punto(instalacion_base):
    punto = Sector.objects.get(id=1).geom.point_on_surface
    return punto.x, punto.y


@pytest.fixture
def con_un_arbol_ya_registrado(punto, cliente_administrador, tmp_path):
    """El árbol que ya estaba en el registro, cargado antes por el mismo panel."""
    planilla = planilla_en(tmp_path, [fila_buena(punto, YA_REGISTRADO, observaciones="Ya hecho")])
    lote = cargar_lote(cliente_administrador, planilla)
    cliente_administrador.post(ruta_lote("confirmar", lote))
    assert Arbol.objects.get().codigo == YA_REGISTRADO


def filas_con_problemas(punto):
    """Un vacío, tres con la coordenada fuera del sector (uno ya registrado) y un repetido."""
    return [
        fila(codigo=VACIO),
        fila_buena(punto, INCONSISTENTES_NUEVOS[0], FUERA_DEL_SECTOR_M + 2),
        fila_buena(punto, YA_REGISTRADO, FUERA_DEL_SECTOR_M + 3, observaciones="Del archivo"),
        fila_buena(punto, REPETIDO, 4),
        fila_buena(punto, REPETIDO, 5, observaciones="Otro molle"),
        fila_buena(punto, INCONSISTENTES_NUEVOS[1], FUERA_DEL_SECTOR_M + 6),
    ]


def pk_de_fila(lote, codigo, indice=0):
    return lote.filas.filter(codigo=codigo).order_by("numero_fila")[indice].pk


def test_con_si_se_revisan_las_filas_y_solo_lo_elegido_entra(
    con_un_arbol_ya_registrado, punto, cliente_administrador, cliente_api, tmp_path
):
    filas = [fila_buena(punto, NUEVO_LISTO, 1), *filas_con_problemas(punto)]
    lote = cargar_lote(cliente_administrador, planilla_en(tmp_path, filas))

    # la alerta cuenta lo que hay que revisar (todo menos el registro listo)
    resumen = cliente_administrador.get(ruta_lote("resumen", lote)).content.decode()
    assert f"Se detectaron {len(filas) - 1} registros inconsistentes o duplicados" in resumen
    assert Arbol.objects.count() == 1  # subir no guarda nada

    # «Sí»: la pantalla de revisión ofrece corregir la coordenada y conservar cada fila con problema
    revision = cliente_administrador.get(ruta_lote("revisar", lote)).content.decode()
    pk_corregido = pk_de_fila(lote, INCONSISTENTES_NUEVOS[0])
    assert f'name="{PREFIJO_CAMPO_CARGA}{pk_corregido}-utm_este_m"' in revision
    assert NUEVO_LISTO not in revision

    # se elige: el primero corregido, el ya registrado sin corregir y el primer repetido
    este_corregido = round(punto[0] + 2, 2)
    elegidas = {
        f"{PREFIJO_CONSERVAR_CARGA}{pk_corregido}": "on",
        f"{PREFIJO_CAMPO_CARGA}{pk_corregido}-utm_este_m": str(este_corregido),
        f"{PREFIJO_CONSERVAR_CARGA}{pk_de_fila(lote, YA_REGISTRADO)}": "on",
        f"{PREFIJO_CONSERVAR_CARGA}{pk_de_fila(lote, REPETIDO, 0)}": "on",
    }
    respuesta = cliente_administrador.post(ruta_lote("revisar", lote), elegidas, follow=True)

    publicados = [NUEVO_LISTO, INCONSISTENTES_NUEVOS[0], REPETIDO]
    no_incorporados = len(filas) - len(publicados) - 1  # sin el que quedó en revisión
    assert (
        f"{len(publicados)} publicados · 1 en revisión · {no_incorporados} no incorporados"
        in respuesta.content.decode()
    )
    # lo que ve el público: lo corregido y completo; lo conservado incompleto y lo no elegido, no
    assert codigos_publicos(cliente_api) == sorted(publicados)
    estados = dict(Arbol.todos.values_list("codigo", "estado_registro"))
    assert estados[YA_REGISTRADO] == ESTADO_REGISTRO_EN_REVISION
    assert all(estados[codigo] == ESTADO_REGISTRO_PUBLICADO for codigo in publicados)
    assert VACIO not in estados and INCONSISTENTES_NUEVOS[1] not in estados
    ubicacion = Arbol.todos.get(codigo=INCONSISTENTES_NUEVOS[0]).ubicacion
    assert ubicacion.transform(SRID_UTM_CENSO, clone=True).x == pytest.approx(
        este_corregido, abs=0.05
    )


def test_con_no_la_base_queda_igual_y_se_avisa_que_no_entro(
    con_un_arbol_ya_registrado, punto, cliente_administrador, cliente_api, tmp_path
):
    lote = cargar_lote(cliente_administrador, planilla_en(tmp_path, filas_con_problemas(punto)))
    base_antes = list(Arbol.todos.order_by("codigo").values())
    publico_antes = foto_publica(cliente_api)

    # «No»: la segunda alerta dice qué pasa con cada código
    aviso = cliente_administrador.get(ruta_lote("no", lote)).content.decode()
    for codigo in [VACIO, *INCONSISTENTES_NUEVOS, REPETIDO]:
        assert f"El árbol {codigo} no está en el registro y no se incorporará" in aviso
    assert f"{YA_REGISTRADO} no se actualiza; se mantiene lo que había" in aviso

    respuesta = cliente_administrador.post(ruta_lote("confirmar", lote), follow=True)

    assert respuesta.status_code == 200
    assert "0 publicados · 0 en revisión" in respuesta.content.decode()
    assert list(Arbol.todos.order_by("codigo").values()) == base_antes
    assert foto_publica(cliente_api) == publico_antes
    assert codigos_publicos(cliente_api) == [YA_REGISTRADO]
