"""Brigadas de campo y sus grupos: quienes registran los árboles."""

from django.contrib.gis.db import models
from simple_history.models import HistoricalRecords

from config.constantes.general import LARGO_TEXTO


class Brigada(models.Model):
    """Una brigada de campo. Sus grupos son los que registran los árboles."""

    nombre = models.CharField(max_length=LARGO_TEXTO, unique=True, verbose_name="nombre")
    activa = models.BooleanField(default=True, verbose_name="activa")
    history = HistoricalRecords()

    class Meta:
        ordering = ["nombre"]
        verbose_name = "brigada"
        verbose_name_plural = "brigadas"

    def __str__(self):
        return self.nombre


class GrupoBrigada(models.Model):
    """Un grupo de una brigada, con sus integrantes y los otros nombres que trae la planilla.

    `integrantes` y `alias` van uno por línea.
    """

    brigada = models.ForeignKey(
        Brigada, on_delete=models.PROTECT, related_name="grupos", verbose_name="brigada"
    )
    nombre = models.CharField(max_length=LARGO_TEXTO, verbose_name="nombre")
    integrantes = models.TextField(
        blank=True, help_text="Un integrante por línea.", verbose_name="integrantes"
    )
    alias = models.TextField(
        blank=True,
        help_text="Otros nombres con que llega el grupo en la planilla, uno por línea.",
        verbose_name="alias",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")
    history = HistoricalRecords()

    class Meta:
        ordering = ["brigada__nombre", "nombre"]
        verbose_name = "grupo de la brigada"
        verbose_name_plural = "grupos de la brigada"
        constraints = [
            models.UniqueConstraint(
                fields=["brigada", "nombre"], name="grupobrigada_brigada_nombre"
            )
        ]

    def __str__(self):
        return f"{self.brigada} · {self.nombre}"
