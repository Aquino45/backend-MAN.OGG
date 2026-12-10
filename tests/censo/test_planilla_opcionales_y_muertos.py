"""BE-036: solo cuentan las 6 columnas; las medidas opcionales no bloquean y un muerto se revisa."""

import pytest

from apps.censo.models import Arbol
from apps.censo.servicios.carga_planilla import evaluar
from apps.censo.servicios.decisiones_planilla import aplicar_decisiones
from apps.censo.servicios.importar_planilla import importar_planilla
from apps.censo.servicios.lectura_planilla import ENCABEZADO_POR_CAMPO, leer
from config.constantes.calidad import (
    ESTADO_REGISTRO_EN_REVISION,
    ESTADO_REGISTRO_PUBLICADO,
    MOTIVO_ARBOL_MUERTO,
    TIPO_INDIVIDUO_MUERTO,
)
from config.constantes.carga import CLASIFICACION_LISTO
from tests.censo.test_planilla_real import (
    ENCABEZADOS_REALES,
    fila_real,
    guardar,
    libro_con,
)

MEDIDAS = ["altura_total_m", "dap_cm", "copa_ns_m", "copa_eo_m", "co2_almacenado_kg"]
FUERA_DE_RANGO = {
    "altura_total_m": 100,
    "dap_cm": 5000,
    "copa_ns_m": 950,
    "copa_eo_m": 320,
    "co2_almacenado_kg": -5,
    "co2_captura_anual_kg": -1,
}
EN_RANGO = {
    "altura_total_m": 8.5,
    "dap_cm": 35,
    "copa_ns_m": 4.5,
    "copa_eo_m": 5,
    "co2_almacenado_kg": 120,
}


def planilla_con(ruta, punto, encabezado, valor):
    fila = [*fila_real("S01-262", punto), valor]
    return guardar(libro_con({"A": [[*ENCABEZADOS_REALES, encabezado], fila]}), ruta)


@pytest.mark.parametrize("campo", sorted(FUERA_DE_RANGO))
def test_una_medida_fuera_de_rango_no_bloquea_no_se_guarda_y_queda_como_nota(
    ruta_planilla, punto_dentro, campo
):
    encabezado = ENCABEZADO_POR_CAMPO[campo]
    ruta = planilla_con(ruta_planilla, punto_dentro, encabezado, FUERA_DE_RANGO[campo])

    reporte = importar_planilla(ruta)

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert reporte.publicados == 1
    assert getattr(arbol, campo) is None
    assert f"{encabezado} en planilla: {FUERA_DE_RANGO[campo]}" in arbol.observaciones
    assert "fuera de rango" in arbol.observaciones


@pytest.mark.parametrize("campo", MEDIDAS)
def test_una_medida_con_texto_no_bloquea_y_queda_como_nota(ruta_planilla, punto_dentro, campo):
    encabezado = ENCABEZADO_POR_CAMPO[campo]
    ruta = planilla_con(ruta_planilla, punto_dentro, encabezado, "no estimable")

    importar_planilla(ruta)

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert getattr(arbol, campo) is None
    assert f"{encabezado} en planilla: no estimable" in arbol.observaciones


@pytest.mark.parametrize("campo", MEDIDAS)
def test_una_medida_en_rango_se_guarda_sin_nota(ruta_planilla, punto_dentro, campo):
    ruta = planilla_con(ruta_planilla, punto_dentro, ENCABEZADO_POR_CAMPO[campo], EN_RANGO[campo])

    importar_planilla(ruta)

    arbol = Arbol.objects.get(codigo="S01-262")
    assert float(getattr(arbol, campo)) == EN_RANGO[campo]
    assert not arbol.observaciones


def test_sin_este_y_norte_el_arbol_sigue_en_revision(ruta_planilla, sectores):
    fila = ["S01-262", "S1", "Molle", "Schinus molle", None, None]
    ruta = guardar(libro_con({"A": [ENCABEZADOS_REALES, fila]}), ruta_planilla)

    importar_planilla(ruta)

    assert Arbol.objects.get(codigo="S01-262").estado_registro == ESTADO_REGISTRO_EN_REVISION


# --- árbol muerto ----------------------------------------------------------------------------


def planilla_de_muerto(ruta, punto, tipo=TIPO_INDIVIDUO_MUERTO, hoja="MUERTOS"):
    encabezados = [*ENCABEZADOS_REALES, ENCABEZADO_POR_CAMPO["tipo_individuo"]]
    return guardar(libro_con({hoja: [encabezados, [*fila_real("S01-262", punto), tipo]]}), ruta)


def test_un_arbol_muerto_va_a_revision_con_el_motivo_arbol_muerto_por_consola(
    ruta_planilla, punto_dentro
):
    reporte = importar_planilla(planilla_de_muerto(ruta_planilla, punto_dentro))

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert arbol.motivos_revision == MOTIVO_ARBOL_MUERTO == "Árbol muerto"
    assert reporte.publicados == 0


def test_un_arbol_muerto_va_a_revision_igual_por_el_panel(ruta_planilla, punto_dentro):
    evaluacion = evaluar(leer(planilla_de_muerto(ruta_planilla, punto_dentro)))

    aplicar_decisiones(evaluacion, {}, conservar_existentes=True)

    arbol = Arbol.objects.get(codigo="S01-262")
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert arbol.motivos_revision == MOTIVO_ARBOL_MUERTO


def test_un_muerto_con_coordenadas_no_cuenta_como_problema_de_datos(ruta_planilla, punto_dentro):
    evaluacion = evaluar(leer(planilla_de_muerto(ruta_planilla, punto_dentro)))

    fila = evaluacion.filas[0]
    assert fila.clasificacion == CLASIFICACION_LISTO
    assert [str(m) for m in fila.motivos] == [MOTIVO_ARBOL_MUERTO]


def test_el_tipo_se_compara_sin_importar_mayusculas_ni_tildes(ruta_planilla, punto_dentro):
    importar_planilla(planilla_de_muerto(ruta_planilla, punto_dentro, tipo="  MUERTO "))

    assert Arbol.objects.get(codigo="S01-262").estado_registro == ESTADO_REGISTRO_EN_REVISION


def test_un_adulto_o_un_juvenil_no_es_un_muerto(ruta_planilla, punto_dentro):
    importar_planilla(planilla_de_muerto(ruta_planilla, punto_dentro, tipo="Adulto", hoja="Molle"))

    assert Arbol.objects.get(codigo="S01-262").estado_registro == ESTADO_REGISTRO_PUBLICADO


def test_un_muerto_sin_coordenadas_trae_los_dos_motivos(ruta_planilla, sectores):
    encabezados = [*ENCABEZADOS_REALES, ENCABEZADO_POR_CAMPO["tipo_individuo"]]
    fila = ["S01-262", "S1", "Molle", "Schinus molle", None, None, "Muerto"]
    importar_planilla(guardar(libro_con({"MUERTOS": [encabezados, fila]}), ruta_planilla))

    motivos = Arbol.objects.get(codigo="S01-262").motivos_revision.splitlines()
    assert MOTIVO_ARBOL_MUERTO in motivos
    assert any("Ubicación" in m for m in motivos)
