"""Textos de ayuda de la cartilla (cápsulas): `AyudaCampo` y `ValorCatalogo`."""

from django.contrib.gis.db import models
from simple_history.models import HistoricalRecords

from config.constantes.catalogos import (
    CAMPOS_CATALOGADOS,
    CAMPOS_CON_AYUDA,
    ETIQUETAS_DE_CAMPOS_CON_AYUDA,
)
from config.constantes.general import LARGO_TEXTO


def _opciones(campos):
    """Opciones de un campo de texto limitado a una lista de nombres de las constantes."""
    return [(campo, ETIQUETAS_DE_CAMPOS_CON_AYUDA.get(campo, campo)) for campo in campos]


class AyudaCampo(models.Model):
    """Qué es un dato de la cartilla, en lenguaje simple: el texto del «?» de ese dato."""

    campo = models.CharField(
        max_length=LARGO_TEXTO,
        unique=True,
        choices=_opciones(CAMPOS_CON_AYUDA),
        verbose_name="dato",
    )
    titulo = models.CharField(max_length=LARGO_TEXTO, verbose_name="título")
    que_es = models.TextField(verbose_name="qué es")
    orden = models.PositiveSmallIntegerField(default=0, verbose_name="orden")
    activo = models.BooleanField(default=True, verbose_name="activa")
    history = HistoricalRecords()

    class Meta:
        ordering = ["orden", "campo"]
        verbose_name = "ayuda de un dato"
        verbose_name_plural = "ayudas de los datos"

    def __str__(self):
        return f"{self.titulo} ({self.campo})"


class ValorCatalogo(models.Model):
    """Un valor de las listas desplegables de la planilla y lo que significa para un árbol.

    `valor` se guarda tal como viene de la planilla; al armar la cartilla se compara normalizado.
    """

    campo = models.CharField(
        max_length=LARGO_TEXTO, choices=_opciones(CAMPOS_CATALOGADOS), verbose_name="dato"
    )
    valor = models.CharField(max_length=LARGO_TEXTO, verbose_name="valor")
    explicacion = models.TextField(
        verbose_name="explicación",
        help_text="Qué significa este valor para un árbol, en lenguaje simple.",
    )
    orden = models.PositiveSmallIntegerField(default=0, verbose_name="orden")
    activo = models.BooleanField(default=True, verbose_name="activo")
    history = HistoricalRecords()

    class Meta:
        ordering = ["campo", "orden", "valor"]
        verbose_name = "valor del catálogo"
        verbose_name_plural = "valores del catálogo"
        constraints = [
            models.UniqueConstraint(fields=["campo", "valor"], name="valorcatalogo_campo_valor")
        ]

    def __str__(self):
        return f"{self.campo}: {self.valor}"
