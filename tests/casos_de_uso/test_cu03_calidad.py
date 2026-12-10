"""CU-03 · Calidad: un registro incompleto queda en revisión y no sale; completo, sale.

Cubre: RF-19, RF-11, RNF-04, RNF-09

Un árbol se da de alta por el panel sin su ubicación: queda en revisión, con su motivo, y el
público no lo ve. Al completarlo en el panel se publica y aparece en la API.
"""

import pytest
from django.urls import reverse

from apps.censo.models import Arbol
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from tests.casos_de_uso.ayudas import (
    cartilla,
    codigos_publicos,
    formulario_de_arbol,
    mensajes,
    punto_en_sector,
    totales_por_sector,
)

pytestmark = pytest.mark.django_db

CODIGO = "S01-A001"
SIN_UBICACION = "Falta el dato «Ubicación»"


def test_incompleto_no_sale_en_la_api_y_al_completarlo_si(
    instalacion_con_origen, cliente_administrador, cliente_api
):
    # alta sin ubicación: queda en revisión y el panel dice por qué
    respuesta = cliente_administrador.post(
        reverse("admin:censo_arbol_add"), formulario_de_arbol(CODIGO), follow=True
    )

    arbol = Arbol.objects.get(codigo=CODIGO)
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert arbol.motivos_revision == SIN_UBICACION
    assert any("quedó en revisión" in m and SIN_UBICACION in m for m in mensajes(respuesta))

    # el público no lo ve: ni la cartilla, ni la lista del sector, ni el total
    assert cartilla(cliente_api, CODIGO).status_code == 404
    assert codigos_publicos(cliente_api) == []
    assert totales_por_sector(cliente_api)[arbol.sector_id] == 0

    # el panel sí lo lista entre los que están en revisión
    en_revision = cliente_administrador.get(
        reverse("admin:censo_arbol_changelist"), {"estado_registro": ESTADO_REGISTRO_EN_REVISION}
    )
    assert [a.codigo for a in en_revision.context["cl"].result_list] == [CODIGO]

    # se completa en el panel: queda publicado y aparece
    datos = formulario_de_arbol(CODIGO, ubicacion=punto_en_sector(arbol.sector_id))
    respuesta = cliente_administrador.post(
        reverse("admin:censo_arbol_change", args=[arbol.pk]), datos, follow=True
    )

    arbol.refresh_from_db()
    assert (arbol.estado_registro, arbol.motivos_revision) == (ESTADO_REGISTRO_PUBLICADO, "")
    assert any(f"{CODIGO} quedó publicado" in m for m in mensajes(respuesta))
    assert cartilla(cliente_api, CODIGO).status_code == 200
    assert codigos_publicos(cliente_api) == [CODIGO]
    assert totales_por_sector(cliente_api)[arbol.sector_id] == 1
