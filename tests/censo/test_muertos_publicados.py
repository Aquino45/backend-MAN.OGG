"""Un muerto con datos válidos se publica, pero no sale en la API pública (contrato 0.11.0)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.censo.models import Arbol
from apps.censo.selectores import conteos_por_sector_y_especie, es_foto_publicada
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from tests.censo.conftest import arbol_de_prueba

MOTIVO_VIEJO = "Árbol muerto"
MOTIVO_UBICACION = "La ubicación cae a 26.0 m del sector 3 (se admiten 15 m)"

pytestmark = pytest.mark.django_db


# --- lo que ve el público ---------------------------------------------------------------------


@pytest.fixture
def cliente_api():
    return APIClient()


def test_un_muerto_publicado_no_sale_en_la_lista_ni_en_el_total_ni_en_la_cartilla(
    cliente_api, sectores
):
    arbol_de_prueba("S01-A001")
    muerto = arbol_de_prueba("S01-A002", tipo_individuo="Muerto")
    assert muerto.estado_registro == ESTADO_REGISTRO_PUBLICADO

    lista = cliente_api.get(reverse("arboles-de-sector", args=[1])).json()
    sectores_api = cliente_api.get(reverse("sectores")).json()
    cartilla = cliente_api.get(reverse("arbol", args=["S01-A002"]))

    assert [f["id"] for f in lista["features"]] == ["S01-A001"]
    assert sectores_api["features"][0]["properties"]["total_arboles"] == 1
    assert cartilla.status_code == 404
    assert cliente_api.get(reverse("arbol", args=["S01-A001"])).status_code == 200
    assert es_foto_publicada(str(muerto.uid)) is False


def test_conteos_cuenta_al_muerto_publicado_solo_como_muerto(sectores):
    arbol_de_prueba("S01-A001")
    arbol_de_prueba("S01-A002", tipo_individuo="Muerto")

    (fila,) = conteos_por_sector_y_especie()

    assert (fila["vivos_publicados"], fila["vivos"], fila["muertos"], fila["en_revision"]) == (
        1,
        1,
        1,
        0,
    )


# --- el comando que publica los ya cargados ---------------------------------------------------


def _muerto_en_revision(codigo, motivos, **campos):
    arbol = arbol_de_prueba(codigo, tipo_individuo="Muerto", **campos)
    Arbol.objects.filter(pk=arbol.pk).update(
        estado_registro=ESTADO_REGISTRO_EN_REVISION, motivos_revision=motivos
    )
    return arbol.pk


def _correr(*opciones):
    salida = StringIO()
    call_command("publicar_muertos", *opciones, stdout=salida)
    return salida.getvalue()


def _estado(pk):
    arbol = Arbol.objects.get(pk=pk)
    return arbol.estado_registro, arbol.motivos_revision


def test_publica_al_muerto_cuyo_unico_motivo_era_arbol_muerto(sectores):
    pk = _muerto_en_revision("S01-A001", MOTIVO_VIEJO)

    salida = _correr()

    assert _estado(pk) == (ESTADO_REGISTRO_PUBLICADO, "")
    assert "Publicados: 1" in salida


def test_al_muerto_con_otros_motivos_solo_le_quita_la_linea_y_sigue_en_revision(sectores):
    pk = _muerto_en_revision("S01-A001", f"{MOTIVO_VIEJO}\n{MOTIVO_UBICACION}")

    _correr()

    assert _estado(pk) == (ESTADO_REGISTRO_EN_REVISION, MOTIVO_UBICACION)


def test_si_hoy_el_muerto_tiene_otro_problema_no_se_publica(sectores):
    pk = _muerto_en_revision("S01-A001", MOTIVO_VIEJO, ubicacion=None)

    _correr()

    estado, motivos = _estado(pk)
    assert estado == ESTADO_REGISTRO_EN_REVISION
    assert "Ubicación" in motivos and MOTIVO_VIEJO not in motivos


def test_no_toca_a_los_vivos_en_revision_ni_a_los_ya_publicados(sectores):
    vivo = arbol_de_prueba("S01-A001")
    Arbol.objects.filter(pk=vivo.pk).update(
        estado_registro=ESTADO_REGISTRO_EN_REVISION,
        motivos_revision="misma ubicación y misma especie que S01-A009; no se incorporó",
    )
    publicado = arbol_de_prueba("S01-A002", tipo_individuo="Muerto")
    antes = {pk: _estado(pk) for pk in (vivo.pk, publicado.pk)}

    salida = _correr()

    assert {pk: _estado(pk) for pk in antes} == antes
    assert "Publicados: 0" in salida


def test_seco_cuenta_pero_no_guarda(sectores):
    pk = _muerto_en_revision("S01-A001", MOTIVO_VIEJO)
    otro = _muerto_en_revision("S01-A002", f"{MOTIVO_VIEJO}\n{MOTIVO_UBICACION}")

    salida = _correr("--seco")

    assert "Publicados: 1" in salida and "no se guardó" in salida
    assert _estado(pk) == (ESTADO_REGISTRO_EN_REVISION, MOTIVO_VIEJO)
    assert _estado(otro)[1] == f"{MOTIVO_VIEJO}\n{MOTIVO_UBICACION}"


def test_repetirlo_no_cambia_nada(sectores):
    _muerto_en_revision("S01-A001", MOTIVO_VIEJO)
    _muerto_en_revision("S01-A002", f"{MOTIVO_VIEJO}\n{MOTIVO_UBICACION}")
    _correr()

    salida = _correr()

    assert "Publicados: 0" in salida and "Línea quitada (siguen en revisión): 0" in salida


def test_deja_constancia_en_el_historial_y_no_cambia_otros_campos(sectores):
    pk = _muerto_en_revision("S01-A001", MOTIVO_VIEJO, observaciones="Nota del campo")

    _correr()

    arbol = Arbol.objects.get(pk=pk)
    assert arbol.observaciones == "Nota del campo"
    assert arbol.es_muerto is True
    assert "muert" in arbol.history.first().history_change_reason.lower()
