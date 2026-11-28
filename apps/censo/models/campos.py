"""Largos y ayudantes de los campos que comparten los modelos del censo.

Los nombres de campo son los del contrato. Los textos opcionales usan null (no "") porque el
contrato distingue «Sin dato» de texto vacío."""
# ruff: noqa: DJ001
# DJ001 desactivado a propósito: el contrato distingue null («Sin dato») de texto vacío,
# así que los textos opcionales usan null=True y nunca guardan "".

from django.contrib.gis.db import models

from config.constantes.general import LARGO_TEXTO

LARGO_CODIGO = 16
"""Largo máximo del código del árbol (el patrón usa 8 caracteres)."""

DIGITOS_MEDIDA = 12
"""Dígitos totales de las medidas decimales."""

DECIMALES_MEDIDA = 3
"""Decimales de las medidas (altura, DAP, copas, CO₂)."""


def _medida(etiqueta):
    """Campo decimal opcional: null significa «Sin dato»."""
    return models.DecimalField(
        max_digits=DIGITOS_MEDIDA,
        decimal_places=DECIMALES_MEDIDA,
        null=True,
        blank=True,
        verbose_name=etiqueta,
    )


def _texto_opcional(etiqueta):
    """Texto corto opcional: null significa «Sin dato»."""
    return models.CharField(max_length=LARGO_TEXTO, null=True, blank=True, verbose_name=etiqueta)


def _valor_del_catalogo(campo, etiqueta):
    """Referencia opcional a un valor del catálogo de ese campo; null significa «Sin dato»."""
    return models.ForeignKey(
        "censo.ValorCatalogo",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        limit_choices_to={"campo": campo},
        verbose_name=etiqueta,
    )
