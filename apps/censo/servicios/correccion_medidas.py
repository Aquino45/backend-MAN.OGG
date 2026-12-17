"""Corrección de medidas mal cargadas (BE-044), con el antes y después de cada árbol.

1. Perímetro guardado como DAP: el DAP sale de la columna de perímetro de la planilla (DAP =
   perímetro/π, como su fórmula) y el CO₂ calculado con el valor erróneo queda en «Sin dato».
2. Captura anual en 0: queda en «Sin dato».

Se puede repetir: lo ya corregido no vuelve a cambiar. Cada cambio queda en `history`.
"""

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from openpyxl import load_workbook

from apps.censo.models import Arbol
from config.constantes.planilla import (
    COLUMNA_PERIMETRO,
    COLUMNAS_PLANILLA,
    DAP_VECES_PARA_SER_PERIMETRO,
)

ENCABEZADO_CODIGO = next(enc for enc, campo in COLUMNAS_PLANILLA.items() if campo == "codigo")
CAMPOS_CO2 = ("co2_almacenado_kg", "co2_captura_anual_kg")


@dataclass
class Cambio:
    codigo: str
    antes: dict
    despues: dict


@dataclass
class Reporte:
    dap: list = field(default_factory=list)
    captura: list = field(default_factory=list)


def perimetros_de(ruta):
    """{código: perímetro en cm} de las celdas con un número escrito (las fórmulas se omiten)."""
    libro = load_workbook(ruta, read_only=True, data_only=True)
    perimetros = {}
    try:
        for hoja in libro.worksheets:
            filas = hoja.iter_rows(values_only=True)
            encabezados = list(next(filas, ()))
            if ENCABEZADO_CODIGO not in encabezados or COLUMNA_PERIMETRO not in encabezados:
                continue
            columna_codigo = encabezados.index(ENCABEZADO_CODIGO)
            columna_perimetro = encabezados.index(COLUMNA_PERIMETRO)
            for fila in filas:
                codigo, perimetro = fila[columna_codigo], fila[columna_perimetro]
                if codigo and isinstance(perimetro, int | float):
                    perimetros[str(codigo).strip()] = Decimal(str(perimetro))
    finally:
        libro.close()
    return perimetros


def _dap_de(perimetro_cm):
    return (perimetro_cm / Decimal(str(math.pi))).quantize(Decimal("0.1"), ROUND_HALF_UP)


@transaction.atomic
def corregir_medidas(ruta, *, solo_co2=False, escribir=True):
    """Corrige (o solo informa, con `escribir=False`) y devuelve el `Reporte`.

    Con `solo_co2` se oculta el CO₂ de los árboles afectados y el DAP queda como está.
    """
    reporte = Reporte()
    perimetros = perimetros_de(ruta)
    for arbol in Arbol.objects.filter(codigo__in=perimetros, dap_cm__isnull=False):
        dap_correcto = _dap_de(perimetros[arbol.codigo])
        if arbol.dap_cm <= dap_correcto * DAP_VECES_PARA_SER_PERIMETRO:
            continue
        nuevos = dict.fromkeys(CAMPOS_CO2)
        if not solo_co2:
            nuevos = {"dap_cm": dap_correcto, **nuevos}
        _aplicar(arbol, nuevos, reporte.dap, escribir)
    for arbol in Arbol.objects.filter(co2_captura_anual_kg=0):
        _aplicar(arbol, {"co2_captura_anual_kg": None}, reporte.captura, escribir)
    return reporte


def _aplicar(arbol, nuevos, cambios, escribir):
    antes = {campo: getattr(arbol, campo) for campo in nuevos}
    if antes == nuevos:
        return
    cambios.append(Cambio(arbol.codigo, antes, nuevos))
    if not escribir:
        return
    for campo, valor in nuevos.items():
        setattr(arbol, campo, valor)
    arbol.co2_simulado = False
    arbol.save(update_fields=[*nuevos, "co2_simulado"])
