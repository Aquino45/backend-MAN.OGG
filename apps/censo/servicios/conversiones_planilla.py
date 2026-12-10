"""Conversión de las celdas de la planilla a texto, número, fecha y sector; no toca la BD.

Lo usan la lectura (`lectura_planilla`), la evaluación (`carga_planilla`) y el lote del panel
(`lote_carga`). Un valor que no sirve no se inventa: se devuelve junto con su texto para avisarlo.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import models

from apps.censo.models import Arbol
from config.constantes.planilla import (
    CAMPOS_DONDE_CERO_ES_SIN_DATO,
    FORMATOS_FECHA_PLANILLA,
    PATRON_ROTULO_SECTOR_PLANILLA,
)

CAMPOS_DECIMALES = {
    campo.name: campo
    for campo in Arbol._meta.get_fields()
    if isinstance(campo, models.DecimalField)
}
"""Campos decimales del modelo: de ellos salen los límites de dígitos (`max_digits`, etc.)."""


def a_json(valor):
    """El valor leído de una celda, listo para guardarse como JSON (las fechas, en ISO)."""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return str(valor)


def entero_sector(valor):
    """El número de sector de la celda: un número o el rótulo «S» + número («S01», «s 1»)."""
    texto = str(valor).strip()
    rotulado = re.fullmatch(PATRON_ROTULO_SECTOR_PLANILLA, texto, re.IGNORECASE)
    try:
        return int(Decimal(rotulado.group(1) if rotulado else texto))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"Sector no válido en la planilla: «{valor}».") from error


def texto_de(valor):
    """Texto sin espacios en los bordes; None si está vacío."""
    if valor is None:
        return None
    return str(valor).strip() or None


def numero_de(valor, campo):
    """Devuelve (Decimal o None, texto no válido o None). Vacío es None sin aviso.

    No es válido lo que no es número ni cabe en el campo decimal del modelo.
    """
    texto = texto_de(valor)
    if texto is None:
        return None, None
    try:
        numero = Decimal(texto.replace(",", "."))
    except InvalidOperation:
        return None, texto
    if isinstance(valor, bool) or not numero.is_finite() or not cabe(numero, campo):
        return None, texto
    if numero == 0 and campo in CAMPOS_DONDE_CERO_ES_SIN_DATO:
        return None, None
    return numero, None


def cabe(numero, campo):
    """True si el número cabe en el DecimalField del modelo (los campos sin modelo, siempre)."""
    campo_modelo = CAMPOS_DECIMALES.get(campo)
    if campo_modelo is None:
        return True
    try:
        redondeado = numero.quantize(Decimal(1).scaleb(-campo_modelo.decimal_places))
    except InvalidOperation:
        return False
    return len(redondeado.as_tuple().digits) <= campo_modelo.max_digits


def fecha_de(valor):
    """Devuelve (date o None, texto no válido o None). Vacío es None sin aviso."""
    if isinstance(valor, datetime):
        return valor.date(), None
    if isinstance(valor, date):
        return valor, None
    texto = texto_de(valor)
    if texto is None:
        return None, None
    for formato in FORMATOS_FECHA_PLANILLA:
        try:
            return datetime.strptime(texto, formato).date(), None
        except ValueError:
            continue
    return None, texto
