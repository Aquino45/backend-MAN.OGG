"""Cargas de planilla desde el panel: la bitácora (`LoteCarga`) y sus filas (`FilaCarga`)."""

from datetime import timedelta

from django.conf import settings
from django.contrib.gis.db import models
from django.utils import timezone

from apps.censo.models.campos import LARGO_CODIGO
from config.constantes.carga import (
    CLASIFICACION_LISTO,
    CLASIFICACIONES_CARGA,
    DECISION_SIN_DECIDIR,
    DECISIONES_FILA_CARGA,
    ESTADO_LOTE_CANCELADO,
    ESTADO_LOTE_VALIDADO,
    ESTADOS_LOTE_CARGA,
)
from config.constantes.general import LARGO_TEXTO
from config.constantes.permisos import PERMISO_CARGAR_PLANILLA


class LoteCargas(models.Manager):
    """Consultas de la bitácora de cargas."""

    def purgar_vencidos(self, horas):
        """Cierra como cancelados los lotes validados hace más de `horas` y borra sus filas."""
        limite = timezone.now() - timedelta(hours=horas)
        vencidos = self.filter(estado=ESTADO_LOTE_VALIDADO, fecha__lt=limite)
        FilaCarga.objects.filter(lote__in=vencidos).delete()
        return vencidos.update(estado=ESTADO_LOTE_CANCELADO)


class LoteCarga(models.Model):
    """Una planilla subida desde el panel: queda de bitácora con sus totales.

    El archivo no se guarda en el servidor, solo su `sha256` y las filas que se leyeron
    (`FilaCarga`), que se borran al confirmar o cancelar. `resultado` lleva los códigos de cada
    grupo cuando la carga se confirma.
    """

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="lotes_de_carga",
        verbose_name="usuario",
    )
    fecha = models.DateTimeField(default=timezone.now, verbose_name="fecha")
    nombre_archivo = models.CharField(max_length=LARGO_TEXTO, verbose_name="nombre del archivo")
    sha256 = models.CharField(max_length=64, verbose_name="huella SHA-256 del archivo")
    estado = models.CharField(
        max_length=LARGO_TEXTO,
        choices=ESTADOS_LOTE_CARGA,
        default=ESTADO_LOTE_VALIDADO,
        verbose_name="estado",
    )
    filas_leidas = models.PositiveIntegerField(default=0, verbose_name="filas leídas")
    listos = models.PositiveIntegerField(default=0, verbose_name="listos")
    con_campos_vacios = models.PositiveIntegerField(default=0, verbose_name="con campos vacíos")
    inconsistentes = models.PositiveIntegerField(default=0, verbose_name="inconsistentes")
    duplicados = models.PositiveIntegerField(default=0, verbose_name="duplicados")
    resultado = models.JSONField(default=dict, blank=True, verbose_name="resultado")
    objects = LoteCargas()

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "carga de planilla"
        verbose_name_plural = "Cargar planilla"
        permissions = [(PERMISO_CARGAR_PLANILLA, "Puede cargar la planilla de la brigada")]

    def cerrar(self, estado, resultado=None):
        """Pasa el lote a `estado`, guarda el resultado y borra las filas que quedaban."""
        self.filas.all().delete()
        self.estado = estado
        self.resultado = resultado or {}
        self.save(update_fields=["estado", "resultado"])

    def __str__(self):
        return f"{self.nombre_archivo} ({self.get_estado_display()})"


class FilaCarga(models.Model):
    """Una fila leída de la planilla de un lote, con lo que se decidió sobre ella.

    `datos` son los valores tal como se leyeron (en JSON) y `motivos`, lo que la regla de calidad
    y la detección de duplicados encontraron: `[{"campo": …, "porque": …}]`.
    """

    lote = models.ForeignKey(
        LoteCarga, on_delete=models.CASCADE, related_name="filas", verbose_name="carga"
    )
    numero_fila = models.PositiveIntegerField(verbose_name="número de fila")
    codigo = models.CharField(max_length=LARGO_CODIGO, verbose_name="código")
    clasificacion = models.CharField(
        max_length=LARGO_TEXTO,
        choices=CLASIFICACIONES_CARGA,
        default=CLASIFICACION_LISTO,
        verbose_name="clasificación",
    )
    datos = models.JSONField(verbose_name="datos")
    motivos = models.JSONField(default=list, blank=True, verbose_name="motivos")
    decision = models.CharField(
        max_length=LARGO_TEXTO,
        choices=DECISIONES_FILA_CARGA,
        default=DECISION_SIN_DECIDIR,
        verbose_name="decisión",
    )

    class Meta:
        ordering = ["numero_fila"]
        verbose_name = "fila de la carga"
        verbose_name_plural = "filas de la carga"
        constraints = [
            models.UniqueConstraint(fields=["lote", "numero_fila"], name="filacarga_lote_fila")
        ]

    def __str__(self):
        return f"{self.codigo} (fila {self.numero_fila})"
