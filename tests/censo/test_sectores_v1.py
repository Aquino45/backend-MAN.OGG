"""Tests de los sectores definitivos (v1) y de los árboles simulados reubicados sobre ellos.

Usan los archivos vigentes del repo: `sectores-utm18s-v1.geojson` (trazo del DXF de Risc y la EP
de Ingeniería Ambiental) y `arboles-demo-v1.json`. Los tests de la v0 siguen usando la v0.
"""

from pathlib import Path

import pytest

from apps.censo.models import Arbol, Sector
from apps.censo.servicios.cargar_demo import cargar_demo
from apps.censo.servicios.importar_sectores import importar_sectores

RAIZ = Path(__file__).resolve().parents[2]
RUTA_SECTORES_V1 = RAIZ / "datos" / "sectores" / "sectores-utm18s-v1.geojson"
RUTA_DEMO_V1 = RAIZ / "datos" / "demo" / "arboles-demo-v1.json"
TOTAL_SECTORES = 5
HECTAREAS_SECTOR_1 = 3.66
HECTAREAS_TOTALES = 47.84
TOLERANCIA_HECTAREAS = 0.005
TOTAL_SIMULADOS = 73


@pytest.mark.django_db
def test_importar_la_v1_carga_5_sectores_definitivos_con_sus_areas():
    reporte = importar_sectores(RUTA_SECTORES_V1)

    assert Sector.objects.count() == TOTAL_SECTORES
    assert not Sector.objects.filter(provisional=True).exists()
    hectareas = {sector.id: sector.hectareas for sector in reporte.sectores}
    assert hectareas[1] == pytest.approx(HECTAREAS_SECTOR_1, abs=TOLERANCIA_HECTAREAS)
    assert reporte.hectareas_totales == pytest.approx(HECTAREAS_TOTALES, abs=TOLERANCIA_HECTAREAS)


@pytest.mark.django_db
def test_los_simulados_v1_caen_todos_dentro_de_su_sector_v1(especies_demo):
    importar_sectores(RUTA_SECTORES_V1)

    reporte = cargar_demo(RUTA_DEMO_V1)

    assert reporte.creados == TOTAL_SIMULADOS
    assert reporte.fuera_de_sector == []
    assert Arbol.objects.filter(demo=True).count() == TOTAL_SIMULADOS
