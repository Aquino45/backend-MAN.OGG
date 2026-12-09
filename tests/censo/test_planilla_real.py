"""La planilla real de campo: columnas mínimas, «Código por ubicación», Este/Norte y varias hojas.

Los libros se arman en cada test con openpyxl; nunca se usa el archivo real.
"""

import pytest
from openpyxl import Workbook

from apps.censo.models import Arbol
from apps.censo.servicios.importar_planilla import importar_planilla
from apps.censo.servicios.lectura_planilla import leer
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from config.constantes.general import SRID_UTM_CENSO

ENCABEZADOS_REALES = [
    "Código por ubicación",
    "Sector",
    "Nombre común",
    "Nombre científico",
    "Este",
    "Norte",
]


def libro_con(hojas):
    """Un libro con `{nombre de hoja: [fila, ...]}`; la primera fila de cada hoja son títulos."""
    libro = Workbook()
    libro.remove(libro.active)
    for nombre, filas in hojas.items():
        hoja = libro.create_sheet(nombre)
        for fila in filas:
            hoja.append(fila)
    return libro


def guardar(libro, ruta):
    libro.save(ruta)
    return ruta


def fila_real(codigo, punto, nombre="Molle", cientifico="Schinus molle", sector="S1"):
    return [codigo, sector, nombre, cientifico, round(punto[0], 2), round(punto[1], 2)]


def test_la_planilla_de_seis_columnas_se_publica(ruta_planilla, punto_dentro):
    libro = libro_con({"Molle": [ENCABEZADOS_REALES, fila_real("S01-262", punto_dentro)]})

    reporte = importar_planilla(guardar(libro, ruta_planilla))

    arbol = Arbol.objects.get(codigo="S01-262")
    assert reporte.publicados == 1
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert arbol.sector_id == 1
    assert arbol.ubicacion.srid == SRID_UTM_CENSO
    assert (round(arbol.ubicacion.x, 2), round(arbol.ubicacion.y, 2)) == (
        round(punto_dentro[0], 2),
        round(punto_dentro[1], 2),
    )
    assert arbol.fuente.endswith("hoja Molle de arb-prueba.xlsx, fila 2")


def test_este_y_norte_dan_el_mismo_punto_que_los_encabezados_utm(punto_dentro):
    con_alias = libro_con({"A": [ENCABEZADOS_REALES, fila_real("S01-262", punto_dentro)]})
    utm = ENCABEZADOS_REALES[:4] + ["UTM Este (m)", "UTM Norte (m)"]
    con_utm = libro_con({"A": [utm, fila_real("S01-262", punto_dentro)]})
    filas = []
    for libro in (con_alias, con_utm):
        from io import BytesIO

        memoria = BytesIO()
        libro.save(memoria)
        filas.append(leer(memoria).filas[0][1])

    assert (filas[0]["utm_este_m"], filas[0]["utm_norte_m"]) == (
        filas[1]["utm_este_m"],
        filas[1]["utm_norte_m"],
    )


def test_el_codigo_por_ubicacion_gana_sobre_el_codigo_arbol(ruta_planilla, punto_dentro):
    encabezados = ["Código árbol", *ENCABEZADOS_REALES]
    fila = ["S1-AM-001", *fila_real("S01-262", punto_dentro)]
    libro = libro_con({"A": [encabezados, fila]})

    importar_planilla(guardar(libro, ruta_planilla))

    assert list(Arbol.objects.values_list("codigo", flat=True)) == ["S01-262"]


def test_el_codigo_arbol_de_las_planillas_viejas_sigue_valiendo(ruta_planilla, punto_dentro):
    encabezados = ["Código árbol", *ENCABEZADOS_REALES[1:]]
    libro = libro_con({"A": [encabezados, fila_real("S01-A001", punto_dentro)]})

    importar_planilla(guardar(libro, ruta_planilla))

    assert Arbol.objects.filter(codigo="S01-A001").exists()


def test_se_leen_todas_las_hojas_con_las_columnas_minimas(ruta_planilla, punto_dentro):
    este, norte = punto_dentro
    libro = libro_con(
        {
            "Molle": [ENCABEZADOS_REALES, fila_real("S01-262", punto_dentro)],
            "Majagua": [
                ENCABEZADOS_REALES,
                fila_real("S01-263", (este + 3, norte), "Majagua", "Hibiscus elatus"),
            ],
            "CANTIDAD": [["Especie según el registro", "Cantidad de árboles"], ["Molle", 1]],
        }
    )

    planilla = leer(guardar(libro, ruta_planilla))

    assert [datos["codigo"] for _, datos in planilla.filas] == ["S01-262", "S01-263"]
    assert len({numero for numero, _ in planilla.filas}) == 2
    assert [datos["hoja_origen"] for _, datos in planilla.filas] == ["Molle", "Majagua"]
    assert any("CANTIDAD" in aviso for aviso in planilla.avisos)


def test_las_hojas_se_importan_con_su_hoja_y_su_fila_en_la_fuente(ruta_planilla, punto_dentro):
    este, norte = punto_dentro
    libro = libro_con(
        {
            "Molle": [ENCABEZADOS_REALES, fila_real("S01-262", punto_dentro)],
            "Majagua": [
                ENCABEZADOS_REALES,
                fila_real("S01-263", (este + 3, norte), "Majagua", "Hibiscus elatus"),
            ],
        }
    )

    reporte = importar_planilla(guardar(libro, ruta_planilla))

    assert reporte.publicados == 2
    assert "hoja Majagua" in Arbol.objects.get(codigo="S01-263").fuente
    assert Arbol.objects.get(codigo="S01-263").fila_origen == 2


def test_un_error_de_formula_se_lee_vacio_y_se_avisa(ruta_planilla, punto_dentro):
    encabezados = [*ENCABEZADOS_REALES, "CO₂ almacenado (kg CO₂e)", "Foto árbol"]
    fila = [*fila_real("S01-262", punto_dentro), "#REF!", "#VALUE!"]
    libro = libro_con({"A": [encabezados, fila]})

    planilla = leer(guardar(libro, ruta_planilla))

    datos = planilla.filas[0][1]
    assert (datos["co2_almacenado_kg"], datos["foto_archivo"]) == (None, None)
    assert "2 celdas con error de fórmula" in " ".join(planilla.avisos)


@pytest.mark.parametrize(
    ("cambio", "faltante"),
    [
        ({"nombre": None}, "nombre_comun"),
        ({"cientifico": None}, "nombre_cientifico"),
    ],
)
def test_sin_un_nombre_el_arbol_queda_en_revision(ruta_planilla, punto_dentro, cambio, faltante):
    libro = libro_con({"A": [ENCABEZADOS_REALES, fila_real("S01-262", punto_dentro, **cambio)]})

    reporte = importar_planilla(guardar(libro, ruta_planilla))

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert reporte.publicados == 0


def test_sin_coordenadas_el_arbol_queda_en_revision(ruta_planilla, sectores):
    libro = libro_con(
        {"A": [ENCABEZADOS_REALES, ["S01-262", "S1", "Molle", "Schinus molle", None, None]]}
    )

    importar_planilla(guardar(libro, ruta_planilla))

    assert Arbol.objects.get(codigo="S01-262").estado_registro == ESTADO_REGISTRO_EN_REVISION


def test_una_especie_que_no_esta_en_la_tabla_no_manda_a_revision(ruta_planilla, punto_dentro):
    libro = libro_con(
        {
            "A": [
                ENCABEZADOS_REALES,
                fila_real("S01-262", punto_dentro, "Cupania", "Cupania cinerea"),
            ]
        }
    )

    importar_planilla(guardar(libro, ruta_planilla))

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert arbol.especie is None


def test_no_estimable_en_la_copa_se_guarda_como_nota_y_no_bloquea(ruta_planilla, punto_dentro):
    encabezados = [*ENCABEZADOS_REALES, "Diámetro copa N-S (m)", "Diámetro copa E-O (m)"]
    fila = [*fila_real("S01-262", punto_dentro), "No estimable", "No estimable"]
    libro = libro_con({"A": [encabezados, fila]})

    importar_planilla(guardar(libro, ruta_planilla))

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert (arbol.copa_ns_m, arbol.copa_eo_m) == (None, None)
    assert "Diámetro copa N-S (m) en planilla: No estimable" in arbol.observaciones


def test_una_altura_fuera_de_rango_sigue_en_revision(ruta_planilla, punto_dentro):
    encabezados = [*ENCABEZADOS_REALES, "Altura total (m)"]
    libro = libro_con({"A": [encabezados, [*fila_real("S01-262", punto_dentro), 100]]})

    importar_planilla(guardar(libro, ruta_planilla))

    assert Arbol.objects.get(codigo="S01-262").estado_registro == ESTADO_REGISTRO_EN_REVISION
