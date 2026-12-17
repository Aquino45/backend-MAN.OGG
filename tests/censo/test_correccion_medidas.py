"""BE-044: el perímetro guardado como DAP se corrige y la captura 0 queda en «Sin dato»."""

from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from openpyxl import Workbook

from apps.censo.models import Arbol
from apps.censo.servicios.conversiones_planilla import numero_de

pytestmark = pytest.mark.django_db

ENCABEZADOS = ["Código por ubicación", "DAP (cm)", "Perímetro medido a 1.30 m (cm)"]


def _planilla(ruta, filas):
    libro = Workbook()
    hoja = libro.active
    hoja.append(ENCABEZADOS)
    for numero, (codigo, perimetro) in enumerate(filas, start=2):
        hoja.append([codigo, f'=IF(ISNUMBER(C{numero}),ROUND(C{numero}/PI(),1),"")', perimetro])
    libro.save(ruta)
    return str(ruta)


def _correr(planilla, *opciones):
    salida = StringIO()
    call_command("corregir_medidas", planilla, *opciones, stdout=salida)
    return salida.getvalue()


@pytest.fixture
def con_perimetro_como_dap(nuevo_arbol):
    return nuevo_arbol(
        "S01-A011",
        dap_cm=Decimal("137"),
        co2_almacenado_kg=Decimal("12250.68"),
        co2_captura_anual_kg=Decimal("346.07"),
    )


@pytest.fixture
def planilla(tmp_path):
    return _planilla(tmp_path / "zona1.xlsx", [("S01-A011", 137), ("S01-A012", 310)])


def _medidas(codigo):
    arbol = Arbol.objects.get(codigo=codigo)
    return arbol.dap_cm, arbol.co2_almacenado_kg, arbol.co2_captura_anual_kg


def test_seco_muestra_el_antes_y_despues_sin_escribir(con_perimetro_como_dap, planilla):
    salida = _correr(planilla, "--seco")

    assert "S01-A011" in salida
    assert "137" in salida and "43.6" in salida
    assert _medidas("S01-A011")[0] == Decimal("137")


def test_corrige_el_dap_y_deja_el_co2_sin_dato(con_perimetro_como_dap, planilla):
    _correr(planilla)

    assert _medidas("S01-A011") == (Decimal("43.6"), None, None)
    assert Arbol.objects.get(codigo="S01-A011").history.count() == 2


def test_repetirlo_no_cambia_nada(con_perimetro_como_dap, planilla):
    _correr(planilla)
    salida = _correr(planilla)

    assert "DAP corregidos: 0" in salida
    assert _medidas("S01-A011")[0] == Decimal("43.6")


def test_solo_co2_oculta_el_co2_y_no_toca_el_dap(con_perimetro_como_dap, planilla):
    _correr(planilla, "--solo-co2")

    assert _medidas("S01-A011") == (Decimal("137"), None, None)


def test_un_dap_correcto_no_se_toca(nuevo_arbol, planilla):
    nuevo_arbol("S01-A012", dap_cm=Decimal("98.7"), co2_almacenado_kg=Decimal("8181.8"))

    _correr(planilla)

    assert _medidas("S01-A012")[:2] == (Decimal("98.7"), Decimal("8181.8"))


def test_la_captura_cero_queda_sin_dato_y_se_conserva_el_almacenado(nuevo_arbol, planilla):
    nuevo_arbol(
        "S03-001",
        sector_id=3,
        co2_almacenado_kg=Decimal("100"),
        co2_captura_anual_kg=Decimal("0"),
    )

    salida = _correr(planilla)

    assert "Capturas en 0 a «Sin dato»: 1" in salida
    assert _medidas("S03-001")[1:] == (Decimal("100"), None)


@pytest.mark.parametrize("valor", [0, "0", "0.00"])
def test_al_leer_una_planilla_la_captura_cero_es_sin_dato(valor):
    assert numero_de(valor, "co2_captura_anual_kg") == (None, None)


def test_el_cero_de_otros_campos_se_respeta():
    assert numero_de(0, "altura_total_m") == (Decimal("0"), None)
