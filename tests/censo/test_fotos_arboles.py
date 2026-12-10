"""Fotos de árboles: importación desde un manifiesto, publicación por la API y servicio de archivos.

Las fotos de prueba se generan aquí; nunca se usan las del censo.
"""

import csv
import io
import os

import pytest
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.urls import reverse
from PIL import Image

from apps.censo.servicios.fotos_arboles import importar_fotos
from config.constantes.fotos import CARPETA_FOTOS, VERSION_COMPLETA, VERSION_MINIATURA
from tests.censo.conftest import arbol_de_prueba

ROJO = (255, 0, 0)
VERDE = (0, 128, 0)
COLUMNAS = ["codigo", "archivo", "incluir", "conservar_alto"]


@pytest.fixture(autouse=True)
def medios(settings, tmp_path):
    """Cada test escribe en su propia carpeta de medios y arranca sin límite de peticiones."""
    cache.clear()
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT / CARPETA_FOTOS


@pytest.fixture
def originales(tmp_path):
    carpeta = tmp_path / "originales"
    carpeta.mkdir()
    return carpeta


def crear_foto(carpeta, nombre, tamano=(900, 1600), franja_roja=0):
    """Foto verde con metadatos EXIF y, si se pide, una franja roja abajo (hace de sello)."""
    imagen = Image.new("RGB", tamano, VERDE)
    if franja_roja:
        imagen.paste(ROJO, (0, tamano[1] - franja_roja, tamano[0], tamano[1]))
    exif = Image.Exif()
    exif[0x010F] = "Camara de prueba"
    imagen.save(carpeta / nombre, exif=exif)


def manifiesto(carpeta, *filas):
    ruta = carpeta / "manifiesto.csv"
    with ruta.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(COLUMNAS)
        escritor.writerows(filas)
    return ruta


def archivos(carpeta):
    return sorted(ruta.name for ruta in carpeta.glob("*")) if carpeta.exists() else []


def test_importa_la_foto_y_su_miniatura_en_webp_sin_metadatos(sectores, originales, medios):
    arbol = arbol_de_prueba()
    crear_foto(originales, "a.jpg", (1800, 3200))
    reporte = importar_fotos(manifiesto(originales, [arbol.codigo, "a.jpg", "si", ""]), originales)

    assert reporte.publicadas == 1
    assert archivos(medios) == [f"{arbol.uid}-mini.webp", f"{arbol.uid}.webp"]
    for nombre, lado in ((f"{arbol.uid}.webp", 1200), (f"{arbol.uid}-mini.webp", 400)):
        with Image.open(medios / nombre) as foto:
            assert foto.format == "WEBP"
            assert max(foto.size) == lado
            assert not foto.getexif()
            assert "icc_profile" not in foto.info


def test_nunca_amplia_una_foto_pequena(sectores, originales, medios):
    arbol = arbol_de_prueba()
    crear_foto(originales, "chica.png", (200, 300))
    importar_fotos(manifiesto(originales, [arbol.codigo, "chica.png", "si", ""]), originales)
    for nombre in archivos(medios):
        with Image.open(medios / nombre) as foto:
            assert foto.size == (200, 300)


def test_conservar_alto_corta_la_franja_de_abajo(sectores, originales, medios):
    arbol = arbol_de_prueba()
    crear_foto(originales, "sello.jpg", (360, 640), franja_roja=64)
    importar_fotos(manifiesto(originales, [arbol.codigo, "sello.jpg", "si", "0.885"]), originales)
    with Image.open(medios / f"{arbol.uid}.webp") as foto:
        assert foto.size == (360, 566)
        rojo, verde, _ = foto.convert("RGB").getpixel((180, foto.height - 1))
        assert verde > rojo


def test_lo_que_deja_de_estar_incluido_se_retira(sectores, originales, medios):
    uno, otro = arbol_de_prueba("S01-A001"), arbol_de_prueba("S01-A002")
    crear_foto(originales, "a.jpg")
    crear_foto(originales, "b.jpg")
    importar_fotos(
        manifiesto(originales, [uno.codigo, "a.jpg", "si", ""], [otro.codigo, "b.jpg", "si", ""]),
        originales,
    )
    reporte = importar_fotos(
        manifiesto(originales, [uno.codigo, "a.jpg", "si", ""], [otro.codigo, "b.jpg", "no", ""]),
        originales,
    )
    assert (reporte.publicadas, reporte.excluidas, reporte.retiradas) == (1, 1, 2)
    assert archivos(medios) == [f"{uno.uid}-mini.webp", f"{uno.uid}.webp"]


@pytest.mark.parametrize(
    "fila_mala",
    [
        ["S01-Z999", "a.jpg", "si", ""],
        ["S01-A002", "no-existe.jpg", "si", ""],
        ["S01-A002", "../fuera.jpg", "si", ""],
        ["S01-A002", "a.jpg", "tal vez", ""],
        ["S01-A002", "a.jpg", "si", "1.5"],
        ["S01-A001", "a.jpg", "si", ""],
    ],
)
def test_un_error_en_el_manifiesto_no_escribe_nada(sectores, originales, medios, fila_mala):
    arbol_de_prueba("S01-A001")
    arbol_de_prueba("S01-A002")
    crear_foto(originales, "a.jpg")
    crear_foto(originales.parent, "fuera.jpg")
    ruta = manifiesto(originales, ["S01-A001", "a.jpg", "si", ""], fila_mala)
    with pytest.raises(ValueError, match="fila 3"):
        importar_fotos(ruta, originales)
    assert archivos(medios) == []


def test_el_comando_en_seco_cuenta_sin_escribir(sectores, originales, medios):
    arbol = arbol_de_prueba()
    crear_foto(originales, "a.jpg")
    salida = io.StringIO()
    ruta = manifiesto(originales, [arbol.codigo, "a.jpg", "si", ""])
    call_command("importar_fotos", str(ruta), str(originales), "--seco", stdout=salida)
    assert "1 fotos publicadas" in salida.getvalue()
    assert archivos(medios) == []


def test_el_comando_explica_el_error(sectores, originales):
    ruta = manifiesto(originales, ["S01-Z999", "a.jpg", "si", ""])
    with pytest.raises(CommandError, match="S01-Z999"):
        call_command("importar_fotos", str(ruta), str(originales))


def test_la_api_da_las_urls_solo_a_los_arboles_con_foto(sectores, originales, cliente_api):
    con_foto, sin_foto = arbol_de_prueba("S01-A001"), arbol_de_prueba("S01-A002")
    crear_foto(originales, "a.jpg")
    importar_fotos(manifiesto(originales, [con_foto.codigo, "a.jpg", "si", ""]), originales)

    lista = cliente_api.get(reverse("arboles-de-sector", kwargs={"sector_id": 1})).json()
    miniaturas = {f["id"]: f["properties"]["foto_miniatura_url"] for f in lista["features"]}
    mini = f"http://testserver/media/{CARPETA_FOTOS}/{con_foto.uid}-mini.webp"
    assert miniaturas == {con_foto.codigo: mini, sin_foto.codigo: None}

    cartilla = cliente_api.get(reverse("arbol", kwargs={"codigo": con_foto.codigo})).json()
    assert cartilla["foto_url"] == f"http://testserver/media/{CARPETA_FOTOS}/{con_foto.uid}.webp"
    assert cartilla["foto_miniatura_url"] == mini

    otra = cliente_api.get(reverse("arbol", kwargs={"codigo": sin_foto.codigo})).json()
    assert (otra["foto_url"], otra["foto_miniatura_url"]) == (None, None)


def test_las_fotos_se_sirven_y_lo_demas_no(sectores, originales, medios, cliente_api):
    arbol = arbol_de_prueba()
    crear_foto(originales, "a.jpg")
    importar_fotos(manifiesto(originales, [arbol.codigo, "a.jpg", "si", ""]), originales)
    (medios / "nota.txt").write_text("privado", encoding="utf-8")

    respuesta = cliente_api.get(f"/media/{CARPETA_FOTOS}/{arbol.uid}.webp")
    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "image/webp"
    respuesta.close()
    for nombre in ("no-existe.webp", "nota.txt", "..%2Fmanage.py"):
        assert cliente_api.get(f"/media/{CARPETA_FOTOS}/{nombre}").status_code == 404


def test_foto_de_arbol_no_publicado_o_huerfana_da_404(sectores, originales, medios, cliente_api):
    arbol = arbol_de_prueba()
    crear_foto(originales, "a.jpg")
    importar_fotos(manifiesto(originales, [arbol.codigo, "a.jpg", "si", ""]), originales)
    (medios / "00000000-0000-0000-0000-000000000000.webp").write_bytes(b"huerfana")

    assert (
        cliente_api.get(
            f"/media/{CARPETA_FOTOS}/00000000-0000-0000-0000-000000000000.webp"
        ).status_code
        == 404
    )
    arbol.estado_registro = "en_revision"
    arbol.save(update_fields=["estado_registro"])
    assert cliente_api.get(f"/media/{CARPETA_FOTOS}/{arbol.uid}.webp").status_code == 404
    assert cliente_api.get(f"/media/{CARPETA_FOTOS}/{arbol.uid}-mini.webp").status_code == 404


def test_ninguna_version_pasa_de_su_peso_maximo(sectores, originales, medios):
    """Ruido puro es el peor caso: si bajar la calidad no basta, la foto se reduce."""
    arbol = arbol_de_prueba()
    Image.frombytes("RGB", (1200, 1600), os.urandom(1200 * 1600 * 3)).save(originales / "r.png")
    importar_fotos(manifiesto(originales, [arbol.codigo, "r.png", "si", ""]), originales)
    assert (medios / f"{arbol.uid}.webp").stat().st_size <= VERSION_COMPLETA["peso_maximo_bytes"]
    mini = medios / f"{arbol.uid}-mini.webp"
    assert mini.stat().st_size <= VERSION_MINIATURA["peso_maximo_bytes"]
