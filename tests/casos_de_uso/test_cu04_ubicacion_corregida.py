"""CU-04 · Se corrige la ubicación de un árbol en el panel y reimportar la planilla no la pisa.

Cubre: RF-09, RF-11, RF-12, RNF-05, RNF-09

Un árbol entra por la planilla; en el panel se mueve su punto; la API lo refleja. Al subir otra
vez la planilla (con las coordenadas viejas y otra observación), gana el panel: la ubicación se
mantiene, el resto se actualiza y la pantalla del resultado lo avisa.
"""

import pytest

from apps.censo.models import Arbol
from config.constantes.carga import AVISO_UBICACION_DEL_PANEL
from tests.casos_de_uso.ayudas import (
    cargar_lote,
    cartilla,
    fila_buena,
    formulario_de_arbol,
    planilla_en,
    punto_en_sector,
    punto_utm,
    ruta_de_cambio,
    ruta_lote,
)

pytestmark = pytest.mark.django_db

CODIGO = "S01-A001"
DESPLAZAMIENTO_M = 6
TOLERANCIA_M = 0.01
OBSERVACION_NUEVA = "Anotado de nuevo por la brigada"


def ubicacion_en_la_api(cliente_api):
    cuerpo = cartilla(cliente_api, CODIGO).json()
    return cuerpo["utm_este_m"], cuerpo["utm_norte_m"]


def subir_y_confirmar(cliente, contenido):
    lote = cargar_lote(cliente, contenido)
    cliente.post(ruta_lote("confirmar", lote))
    lote.refresh_from_db()
    return lote


def test_la_ubicacion_corregida_en_el_panel_sobrevive_a_reimportar_la_planilla(
    instalacion_con_origen, cliente_administrador, cliente_api, tmp_path
):
    origen = punto_en_sector(1)
    planilla = planilla_en(tmp_path, [fila_buena((origen.x, origen.y), CODIGO)])
    subir_y_confirmar(cliente_administrador, planilla)
    assert ubicacion_en_la_api(cliente_api) == pytest.approx((origen.x, origen.y), abs=TOLERANCIA_M)

    # se corrige el punto en el panel (UTM) y la API lo refleja
    arbol = Arbol.objects.get(codigo=CODIGO)
    corregido = punto_utm(origen.x + DESPLAZAMIENTO_M, origen.y)
    datos = formulario_de_arbol(CODIGO, 1, corregido, demo="", co2_simulado="", fuente=arbol.fuente)
    respuesta = cliente_administrador.post(ruta_de_cambio(CODIGO), datos)

    assert respuesta.status_code == 302
    arbol.refresh_from_db()
    assert arbol.ubicacion_editada_en_panel is True
    assert ubicacion_en_la_api(cliente_api) == pytest.approx(
        (corregido.x, corregido.y), abs=TOLERANCIA_M
    )

    # se vuelve a subir la planilla, con las coordenadas de antes y otra observación
    otra_vez = planilla_en(
        tmp_path, [fila_buena((origen.x, origen.y), CODIGO, observaciones=OBSERVACION_NUEVA)]
    )
    lote = subir_y_confirmar(cliente_administrador, otra_vez)

    assert ubicacion_en_la_api(cliente_api) == pytest.approx(
        (corregido.x, corregido.y), abs=TOLERANCIA_M
    )
    assert cartilla(cliente_api, CODIGO).json()["observaciones"] == OBSERVACION_NUEVA
    assert lote.resultado["ubicaciones_del_panel"] == [CODIGO]
    pantalla = cliente_administrador.get(ruta_lote("resultado", lote)).content.decode()
    assert AVISO_UBICACION_DEL_PANEL in pantalla and CODIGO in pantalla
    assert Arbol.todos.filter(codigo=CODIGO).count() == 1
