"""BE-040: muertos y sin ubicar se cuentan como números; la regla, los conteos y la consola."""

import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.censo.models import Arbol
from apps.censo.selectores import conteos_por_sector_y_especie, publicados
from apps.censo.servicios.calidad_registro import aplicar, recalcular_calidad
from apps.censo.servicios.importar_planilla import importar_planilla
from config.constantes.calidad import (
    ESTADO_REGISTRO_EN_REVISION,
    ESTADO_REGISTRO_PUBLICADO,
    NOMBRE_HOJA_MUERTOS,
)
from tests.censo.conftest import arbol_de_prueba, crear_planilla, fila
from tests.censo.test_planilla_real import ENCABEZADOS_REALES, fila_real, guardar, libro_con

RUTA_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validar_contrato.py"


def _contrato():
    especificacion = importlib.util.spec_from_file_location("validar_contrato", RUTA_SCRIPT)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


validar_contrato = _contrato()


# --- quién es un árbol muerto ---------------------------------------------------------------


def test_el_tipo_muerto_marca_el_arbol_y_no_lo_manda_a_revision(sectores):
    arbol = arbol_de_prueba(tipo_individuo="Muerto")

    assert arbol.es_muerto is True
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert arbol.motivos_revision == ""


def test_la_hoja_muertos_tambien_marca_el_arbol_aunque_no_traiga_tipo(sectores):
    arbol = arbol_de_prueba(hoja_origen=NOMBRE_HOJA_MUERTOS)

    assert arbol.es_muerto is True
    assert arbol.motivos_revision == ""


@pytest.mark.parametrize("hoja", ["muertos", " MUERTOS "])
def test_la_hoja_se_compara_sin_importar_mayusculas_ni_espacios(sectores, hoja):
    assert arbol_de_prueba(hoja_origen=hoja).es_muerto is True


def test_un_arbol_vivo_no_es_muerto(sectores):
    arbol = arbol_de_prueba(tipo_individuo="Adulto", hoja_origen="Molle")

    assert arbol.es_muerto is False
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO


def test_al_corregir_el_tipo_o_la_hoja_el_arbol_deja_de_ser_muerto(sectores):
    arbol = arbol_de_prueba(hoja_origen=NOMBRE_HOJA_MUERTOS)
    arbol.hoja_origen = "Molle"

    aplicar(arbol)

    assert arbol.es_muerto is False
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO


def test_un_muerto_sin_coordenadas_queda_en_revision_solo_por_la_ubicacion(sectores):
    arbol = arbol_de_prueba(hoja_origen=NOMBRE_HOJA_MUERTOS, ubicacion=None)

    motivos = arbol.motivos_revision.splitlines()
    assert arbol.es_muerto is True
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert len(motivos) == 1 and "Ubicación" in motivos[0]


# --- la planilla guarda su hoja y la regla actúa al importar ---------------------------------


def test_la_consola_guarda_la_hoja_y_marca_la_hoja_muertos(ruta_planilla, punto_dentro):
    libro = libro_con(
        {
            "MUERTOS": [ENCABEZADOS_REALES, fila_real("S01-262", punto_dentro)],
            "Molle": [ENCABEZADOS_REALES, fila_real("S01-263", punto_dentro, sector="S1")],
        }
    )
    # dos puntos distintos para no chocar como duplicado de ubicación
    libro["Molle"].cell(row=2, column=5, value=round(punto_dentro[0] + 3, 2))

    importar_planilla(guardar(libro, ruta_planilla))

    muerto, vivo = Arbol.objects.get(codigo="S01-262"), Arbol.objects.get(codigo="S01-263")
    assert (muerto.hoja_origen, muerto.es_muerto) == ("MUERTOS", True)
    assert muerto.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert (vivo.hoja_origen, vivo.es_muerto) == ("Molle", False)
    assert vivo.estado_registro == ESTADO_REGISTRO_PUBLICADO


# --- la altura fuera de rango no bloquea ni siquiera guardada --------------------------------


def test_una_altura_guardada_fuera_de_rango_no_se_conserva_y_deja_nota(sectores):
    arbol = arbol_de_prueba(altura_total_m=Decimal("100"))

    assert arbol.altura_total_m is None
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert "Altura total: 100" in arbol.observaciones
    assert "no se guardó" in arbol.observaciones


def test_la_nota_de_la_medida_se_suma_a_las_observaciones_y_no_se_repite(sectores):
    arbol = arbol_de_prueba(altura_total_m=Decimal("100"), observaciones="Junto a la banca")

    aplicar(arbol)

    assert arbol.observaciones.startswith("Junto a la banca; Altura total: 100")
    assert arbol.observaciones.count("Altura total") == 1


def test_recalcular_calidad_publica_el_arbol_con_altura_de_100_m(sectores):
    arbol = arbol_de_prueba("S01-A033")
    Arbol.objects.filter(pk=arbol.pk).update(
        altura_total_m=Decimal("100"), estado_registro=ESTADO_REGISTRO_EN_REVISION
    )

    reporte = recalcular_calidad()

    arbol.refresh_from_db()
    assert reporte.cambiaron == 1
    assert arbol.altura_total_m is None
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert "Altura total: 100" in arbol.observaciones
    assert recalcular_calidad().cambiaron == 0


def test_recalcular_calidad_marca_los_muertos_de_la_hoja_y_los_saca_de_la_lista(sectores):
    arbol = arbol_de_prueba("S01-A034")
    Arbol.objects.filter(pk=arbol.pk).update(hoja_origen=NOMBRE_HOJA_MUERTOS)

    recalcular_calidad()

    arbol.refresh_from_db()
    assert arbol.es_muerto is True
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert not publicados().filter(pk=arbol.pk).exists()
    assert recalcular_calidad().cambiaron == 0


# --- los conteos -----------------------------------------------------------------------------


def un_arbol_de_cada_categoria():
    """Molle del sector 1: 2 vivos publicados, 1 sin ubicar, 2 muertos y 1 en revisión."""
    arbol_de_prueba("S01-A001")
    arbol_de_prueba("S01-A002")
    arbol_de_prueba("S01-A003", ubicacion=None)
    arbol_de_prueba("S01-A004", tipo_individuo="Muerto")
    arbol_de_prueba("S01-A005", hoja_origen=NOMBRE_HOJA_MUERTOS, ubicacion=None)
    en_revision = arbol_de_prueba("S01-A006")
    Arbol.objects.filter(pk=en_revision.pk).update(estado_registro=ESTADO_REGISTRO_EN_REVISION)


def test_cada_arbol_cuenta_una_sola_vez_en_su_categoria(sectores):
    un_arbol_de_cada_categoria()

    (fila_molle,) = conteos_por_sector_y_especie()

    assert fila_molle == {
        "sector": 1,
        "nombre_cientifico": "Schinus molle",
        "nombre_comun": "Molle",
        "vivos_publicados": 2,
        "sin_ubicar": 1,
        "vivos": 3,
        "muertos": 2,
        "en_revision": 1,
    }


def test_el_total_del_sector_cuadra_con_las_cuatro_categorias(sectores):
    un_arbol_de_cada_categoria()

    (fila_molle,) = conteos_por_sector_y_especie()

    cuadre = fila_molle["vivos"] + fila_molle["muertos"] + fila_molle["en_revision"]
    assert cuadre == Arbol.objects.count() == 6
    assert fila_molle["vivos"] == fila_molle["vivos_publicados"] + fila_molle["sin_ubicar"]


def test_lo_que_esta_en_la_papelera_no_se_cuenta(sectores):
    arbol = arbol_de_prueba("S01-A001")
    arbol_de_prueba("S01-A002")
    Arbol.objects.filter(pk=arbol.pk).update(eliminado_en=timezone.now())

    (fila_molle,) = conteos_por_sector_y_especie()

    assert fila_molle["vivos_publicados"] == 1


def test_los_arboles_sin_especie_se_cuentan_con_el_nombre_de_la_planilla(sectores):
    sin_especie = arbol_de_prueba("S01-A001")
    Arbol.objects.filter(pk=sin_especie.pk).update(
        especie=None,
        valores_originales={
            "nombre_cientifico": "Por verificar",
            "nombre_comun": "No identificado",
        },
    )

    filas = {f["nombre_cientifico"]: f for f in conteos_por_sector_y_especie()}

    assert filas["Por verificar"]["nombre_comun"] == "No identificado"
    assert filas["Por verificar"]["vivos_publicados"] == 1


def test_los_sectores_y_las_especies_van_en_filas_separadas_y_ordenadas(sectores):
    arbol_de_prueba("S01-A001")
    arbol_de_prueba(
        "S02-A001", sector_id=2, nombre_comun="Palma real", nombre_cientifico="Roystonea regia"
    )
    arbol_de_prueba("S01-A002", nombre_comun="Palma real", nombre_cientifico="Roystonea regia")

    filas = conteos_por_sector_y_especie()

    assert [(f["sector"], f["nombre_cientifico"]) for f in filas] == [
        (1, "Roystonea regia"),
        (1, "Schinus molle"),
        (2, "Roystonea regia"),
    ]


def test_los_conteos_salen_de_una_sola_consulta(sectores, django_assert_num_queries):
    un_arbol_de_cada_categoria()

    with django_assert_num_queries(1):
        conteos_por_sector_y_especie()


# --- la ruta /conteos ------------------------------------------------------------------------


@pytest.fixture
def cliente_api():
    return APIClient()


def pedir(cliente):
    return cliente.get(reverse("conteos"))


def test_la_ruta_responde_con_la_forma_del_contrato(cliente_api, sectores):
    un_arbol_de_cada_categoria()

    respuesta = pedir(cliente_api)

    assert respuesta.status_code == 200
    validador = validar_contrato.validador_de_schema(validar_contrato.cargar_contrato(), "Conteos")
    assert validador.is_valid(respuesta.json())
    assert respuesta.json()["filas"][0]["muertos"] == 2


def test_sin_arboles_la_ruta_da_una_lista_vacia(cliente_api, sectores):
    assert pedir(cliente_api).json() == {"filas": []}


def test_la_ruta_es_solo_de_lectura(cliente_api, sectores):
    for metodo in ("post", "put", "patch", "delete"):
        assert getattr(cliente_api, metodo)(reverse("conteos")).status_code in (403, 405)


def test_los_conteos_cambian_solos_al_reimportar_la_planilla(cliente_api, ruta_planilla, sectores):
    punto = sectores_punto()
    libro = libro_con({"Molle": [ENCABEZADOS_REALES, fila_real("S01-262", punto)]})
    importar_planilla(guardar(libro, ruta_planilla))
    antes = pedir(cliente_api).json()["filas"][0]

    libro_nuevo = libro_con({"MUERTOS": [ENCABEZADOS_REALES, fila_real("S01-262", punto)]})
    importar_planilla(guardar(libro_nuevo, ruta_planilla))
    despues = pedir(cliente_api).json()["filas"][0]

    assert (antes["vivos_publicados"], antes["muertos"]) == (1, 0)
    assert (despues["vivos_publicados"], despues["muertos"]) == (0, 1)


def sectores_punto():
    from apps.censo.models import Sector

    punto = Sector.objects.get(id=1).geom.point_on_surface
    return punto.x, punto.y


# --- la consola ya no pisa con vacío ----------------------------------------------------------


def test_la_consola_no_borra_lo_que_la_planilla_no_trae(ruta_planilla, sectores):
    existente = arbol_de_prueba("S01-A001", dap_cm=Decimal("40"), observaciones="Dato del campo")
    punto = (existente.ubicacion.x, existente.ubicacion.y)
    crear_planilla(
        ruta_planilla,
        [fila(utm_este_m=punto[0], utm_norte_m=punto[1], altura_total_m=7, dap_cm=None)],
    )

    importar_planilla(ruta_planilla)

    arbol = Arbol.objects.get(codigo="S01-A001")
    assert arbol.dap_cm == Decimal("40")
    assert arbol.observaciones == "Dato del campo"
    assert arbol.altura_total_m == Decimal("7")


def test_la_consola_si_actualiza_lo_que_la_planilla_trae(ruta_planilla, sectores):
    existente = arbol_de_prueba("S01-A001", dap_cm=Decimal("40"))
    punto = (existente.ubicacion.x, existente.ubicacion.y)
    crear_planilla(ruta_planilla, [fila(utm_este_m=punto[0], utm_norte_m=punto[1], dap_cm=55)])

    importar_planilla(ruta_planilla)

    assert Arbol.objects.get(codigo="S01-A001").dap_cm == Decimal("55")
