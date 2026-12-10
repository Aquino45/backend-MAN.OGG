"""La planilla subida se comprueba antes de abrirla: tiene que ser un libro de Excel de verdad.

Un `.xlsx` es un ZIP con piezas conocidas. Un archivo cualquiera renombrado, un libro con macros
o una «bomba» comprimida se rechazan con un mensaje claro y sin que openpyxl llegue a abrirlos.
Las planillas se arman en el test; nunca se usa el archivo real.
"""

import zipfile
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.censo.models import LoteCarga
from apps.censo.servicios import lectura_planilla
from apps.censo.servicios.validar_subida import validar_libro_de_excel
from config.constantes.carga import (
    MENSAJE_CARGA_CON_MACROS,
    MENSAJE_CARGA_MUY_GRANDE_AL_ABRIR,
    MENSAJE_CARGA_NO_ES_EXCEL,
    PIEZA_DE_MACROS,
    PIEZAS_DE_UN_LIBRO_DE_EXCEL,
    TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES,
    TAMANO_MAXIMO_PLANILLA_BYTES,
)
from config.constantes.general import BYTES_POR_MB
from tests.censo.conftest import NOMBRE_ARCHIVO, crear_planilla, fila

URL_SUBIR = "admin:censo_lotecarga_changelist"
RELLENO = b"0" * 4096
"""Contenido muy repetido: se comprime casi a nada, como en una bomba comprimida."""

pytestmark = pytest.mark.usefixtures("especie_molle")


def zip_con(piezas):
    """Un ZIP en memoria con las piezas dadas, como `{nombre: bytes}`."""
    memoria = BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as archivo:
        for nombre, contenido in piezas.items():
            archivo.writestr(nombre, contenido)
    return memoria.getvalue()


def con_pieza_extra(libro, nombre, contenido):
    """El mismo libro con una pieza más dentro del ZIP."""
    memoria = BytesIO(libro)
    with zipfile.ZipFile(memoria, "a", zipfile.ZIP_DEFLATED) as archivo:
        archivo.writestr(nombre, contenido)
    return memoria.getvalue()


@pytest.fixture
def libro_bueno(tmp_path):
    return crear_planilla(tmp_path / NOMBRE_ARCHIVO, [fila()]).read_bytes()


@pytest.fixture
def libro_con_macros(libro_bueno):
    return con_pieza_extra(libro_bueno, f"xl/{PIEZA_DE_MACROS}", b"macros")


@pytest.fixture
def bomba_comprimida():
    """Un ZIP con las piezas de un libro que pesa poco y, al abrirse, pasa del tope."""
    veces = TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES // len(RELLENO) + 1
    piezas = dict.fromkeys(PIEZAS_DE_UN_LIBRO_DE_EXCEL, b"<x/>")
    piezas["xl/worksheets/sheet1.xml"] = RELLENO * veces
    return zip_con(piezas)


@pytest.fixture
def openpyxl_vigilado(monkeypatch):
    """Cuenta cuántas veces se intenta abrir un libro con openpyxl."""
    aperturas = []
    original = lectura_planilla.load_workbook

    def abrir(*argumentos, **opciones):
        aperturas.append(argumentos)
        return original(*argumentos, **opciones)

    monkeypatch.setattr(lectura_planilla, "load_workbook", abrir)
    return aperturas


def subir(cliente, contenido, nombre=NOMBRE_ARCHIVO):
    return cliente.post(reverse(URL_SUBIR), {"planilla": SimpleUploadedFile(nombre, contenido)})


def rechazada(cliente, contenido):
    respuesta = subir(cliente, contenido)
    assert respuesta.status_code == 200
    assert not LoteCarga.objects.exists()
    return respuesta.content.decode()


# --- la comprobación, sola -----------------------------------------------------------------


def test_un_libro_de_excel_de_verdad_pasa(libro_bueno):
    assert validar_libro_de_excel(libro_bueno, NOMBRE_ARCHIVO) is None


@pytest.mark.parametrize(
    "contenido",
    [
        pytest.param(b"", id="vacio"),
        pytest.param(b"no soy un excel", id="texto"),
        pytest.param(b"PK\x03\x04 pero cortado", id="zip-cortado"),
        pytest.param(zip_con({"leeme.txt": b"hola"}), id="zip-que-no-es-un-libro"),
        pytest.param(zip_con({"[Content_Types].xml": b"<x/>"}), id="libro-sin-workbook"),
    ],
)
def test_lo_que_no_es_un_libro_de_excel_se_rechaza(contenido):
    with pytest.raises(ValueError) as error:
        validar_libro_de_excel(contenido, NOMBRE_ARCHIVO)

    assert str(error.value) == MENSAJE_CARGA_NO_ES_EXCEL.format(nombre=NOMBRE_ARCHIVO)


def test_un_libro_con_macros_se_rechaza(libro_con_macros):
    with pytest.raises(ValueError) as error:
        validar_libro_de_excel(libro_con_macros, NOMBRE_ARCHIVO)

    assert str(error.value) == MENSAJE_CARGA_CON_MACROS


def test_una_bomba_comprimida_se_rechaza_por_lo_que_ocupa_al_abrirse(bomba_comprimida):
    assert len(bomba_comprimida) < TAMANO_MAXIMO_PLANILLA_BYTES  # pasa el tope de tamaño subido

    with pytest.raises(ValueError) as error:
        validar_libro_de_excel(bomba_comprimida, NOMBRE_ARCHIVO)

    maximo_mb = TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES / BYTES_POR_MB
    assert str(error.value) == MENSAJE_CARGA_MUY_GRANDE_AL_ABRIR.format(maximo_mb=maximo_mb)


def test_el_tope_al_abrirse_es_mayor_que_el_tope_del_archivo_subido():
    assert TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES > TAMANO_MAXIMO_PLANILLA_BYTES


# --- por el panel: se rechaza antes de abrir el archivo ---------------------------------------


def test_un_zip_renombrado_se_rechaza_sin_abrirlo(cliente_administrador, openpyxl_vigilado):
    cuerpo = rechazada(cliente_administrador, zip_con({"leeme.txt": b"hola"}))

    assert MENSAJE_CARGA_NO_ES_EXCEL.format(nombre=NOMBRE_ARCHIVO) in cuerpo
    assert openpyxl_vigilado == []


def test_un_libro_con_macros_se_rechaza_sin_abrirlo(
    cliente_administrador, libro_con_macros, openpyxl_vigilado
):
    cuerpo = rechazada(cliente_administrador, libro_con_macros)

    assert MENSAJE_CARGA_CON_MACROS in cuerpo
    assert openpyxl_vigilado == []


def test_una_bomba_comprimida_se_rechaza_sin_abrirla(
    cliente_administrador, bomba_comprimida, openpyxl_vigilado
):
    cuerpo = rechazada(cliente_administrador, bomba_comprimida)

    assert "al abrirlo" in cuerpo
    assert openpyxl_vigilado == []


@pytest.mark.usefixtures("sectores")
def test_un_libro_bueno_se_abre_y_queda_su_lote(
    cliente_administrador, libro_bueno, openpyxl_vigilado
):
    respuesta = subir(cliente_administrador, libro_bueno)

    assert respuesta.status_code == 302
    assert LoteCarga.objects.count() == 1
    assert openpyxl_vigilado != []
