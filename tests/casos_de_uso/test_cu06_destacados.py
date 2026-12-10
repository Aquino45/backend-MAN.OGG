"""CU-06 · Destacados: no se puede pasar del tope por sector.

Cubre: RF-14, RF-11, RNF-09

Por el panel se marcan destacados hasta el tope de un sector; el siguiente se rechaza con su
aviso, otro sector sigue aceptando y, al quitar una marca, el sector vuelve a tener lugar. Lo que
cuenta es lo que muestra la API pública.
"""

import pytest
from django.urls import reverse

from apps.censo.models import Arbol
from config.constantes.general import TOPE_DESTACADOS_POR_SECTOR
from tests.casos_de_uso.ayudas import (
    arboles_publicos_de,
    formulario_de_arbol,
    punto_en_sector,
)

pytestmark = pytest.mark.django_db

MOTIVO_DESTACADO = "Ejemplar de mayor copa del sector"
SEPARACION_M = 3
SECTOR_LLENO = 1
OTRO_SECTOR = 2


def codigo_de(sector_id, numero):
    return f"S{sector_id:02d}-A{numero:03d}"


def marcar_destacado(cliente, sector_id, numero):
    """Da de alta por el panel un árbol destacado y devuelve la respuesta (302 si se guardó)."""
    ubicacion = punto_en_sector(sector_id, numero * SEPARACION_M)
    datos = formulario_de_arbol(
        codigo_de(sector_id, numero),
        sector_id,
        ubicacion,
        destacado="on",
        motivo_destacado=MOTIVO_DESTACADO,
    )
    return cliente.post(reverse("admin:censo_arbol_add"), datos)


def destacados_en_la_api(cliente_api, sector_id):
    arboles = arboles_publicos_de(cliente_api, sector_id)
    return sorted(a["id"] for a in arboles if a["properties"]["destacado"])


def test_el_sector_no_pasa_del_tope_de_destacados(
    instalacion_con_origen, cliente_administrador, cliente_api
):
    for numero in range(1, TOPE_DESTACADOS_POR_SECTOR + 1):
        assert marcar_destacado(cliente_administrador, SECTOR_LLENO, numero).status_code == 302
    llenos = [codigo_de(SECTOR_LLENO, n) for n in range(1, TOPE_DESTACADOS_POR_SECTOR + 1)]
    assert destacados_en_la_api(cliente_api, SECTOR_LLENO) == llenos

    # uno más en el mismo sector: el formulario lo rechaza y la API sigue igual
    excedente = TOPE_DESTACADOS_POR_SECTOR + 1
    respuesta = marcar_destacado(cliente_administrador, SECTOR_LLENO, excedente)

    assert respuesta.status_code == 200
    assert "destacado" in respuesta.context["adminform"].form.errors
    assert not Arbol.todos.filter(codigo=codigo_de(SECTOR_LLENO, excedente)).exists()
    assert destacados_en_la_api(cliente_api, SECTOR_LLENO) == llenos

    # el tope es por sector: otro sector acepta el suyo
    assert marcar_destacado(cliente_administrador, OTRO_SECTOR, 1).status_code == 302
    assert destacados_en_la_api(cliente_api, OTRO_SECTOR) == [codigo_de(OTRO_SECTOR, 1)]

    # al quitar la marca de uno, el sector tiene lugar otra vez
    primero = Arbol.objects.get(codigo=llenos[0])
    quitar = formulario_de_arbol(
        llenos[0], SECTOR_LLENO, punto_en_sector(SECTOR_LLENO, SEPARACION_M), destacado=""
    )
    cliente_administrador.post(reverse("admin:censo_arbol_change", args=[primero.pk]), quitar)
    assert marcar_destacado(cliente_administrador, SECTOR_LLENO, excedente).status_code == 302
    assert len(destacados_en_la_api(cliente_api, SECTOR_LLENO)) == TOPE_DESTACADOS_POR_SECTOR
    assert llenos[0] not in destacados_en_la_api(cliente_api, SECTOR_LLENO)
