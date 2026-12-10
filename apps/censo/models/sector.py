# ruff: noqa: DJ001
# DJ001 desactivado a propósito: el contrato distingue null («Sin dato») de texto vacío.
"""Sector: la zona del campus en la que está cada árbol."""

from django.contrib.gis.db import models
from simple_history.models import HistoricalRecords

from config.constantes.general import LARGO_TEXTO, SRID_UTM_CENSO


class Sector(models.Model):
    """Zona del campus. Su `id` viene del GeoJSON de sectores."""

    id = models.PositiveSmallIntegerField(primary_key=True, verbose_name="número")
    nombre = models.CharField(max_length=LARGO_TEXTO, verbose_name="nombre")
    geom = models.PolygonField(srid=SRID_UTM_CENSO, verbose_name="fronteras del sector")
    color = models.CharField(max_length=LARGO_TEXTO, null=True, blank=True, verbose_name="color")
    provisional = models.BooleanField(default=False, verbose_name="límites provisionales")
    fuente = models.TextField(verbose_name="fuente")
    history = HistoricalRecords()

    class Meta:
        ordering = ["id"]
        verbose_name = "sector"
        verbose_name_plural = "sectores"

    def __str__(self):
        return self.nombre
