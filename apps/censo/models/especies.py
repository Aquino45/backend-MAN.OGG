# ruff: noqa: DJ001
# DJ001 desactivado a propósito: el contrato distingue null («Sin dato») de texto vacío,
# así que los textos opcionales usan null=True y nunca guardan "".
"""Especies: la tabla de la que el árbol toma su nombre, su origen y la ficha de la cartilla."""

from django.contrib.gis.db import models
from django.core.exceptions import ValidationError
from django.db.models import Q
from simple_history.models import HistoricalRecords

from apps.censo.models.campos import texto_opcional
from config.constantes.catalogos import (
    CAMPO_ORIGEN,
    CONFIANZA_BAJA,
    CONFIANZAS_FICHA,
    DECIMALES_DENSIDAD_MADERA,
    DIGITOS_DENSIDAD_MADERA,
    FORMAS_ESPECIE,
    MENSAJE_CONFIANZA_BAJA_SIN_MARCA,
    MENSAJE_FICHA_PUBLICADA_INCOMPLETA,
)
from config.constantes.general import LARGO_TEXTO


class Especie(models.Model):
    """Una especie del censo, con su origen y su ficha de ayuda para la cartilla.

    `alias` son otros nombres con que llega la especie en la planilla (uno por línea) y
    `beneficios` y `datos_curiosos`, uno por línea. La ficha sale en la cartilla solo si
    `ficha_publicada` (con el OK del stakeholder) y siempre cita su fuente (una por línea).
    `confianza_ficha` y `notas_revision` son internas: nunca salen por la API. Una ficha de
    confianza baja solo se publica a propósito, con `publicacion_provisional`. `revisada` en
    falso dice que la especie se creó a partir de un nombre que nadie ha confirmado todavía.
    """

    nombre_cientifico = models.CharField(
        max_length=LARGO_TEXTO, unique=True, verbose_name="nombre científico"
    )
    nombre_comun = texto_opcional("nombre común")
    alias = models.TextField(
        blank=True, help_text="Otros nombres de la especie, uno por línea.", verbose_name="alias"
    )
    familia = texto_opcional("familia")
    origen = models.ForeignKey(
        "censo.ValorCatalogo",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="especies",
        limit_choices_to={"campo": CAMPO_ORIGEN},
        verbose_name="origen",
    )
    forma = models.CharField(
        max_length=LARGO_TEXTO, choices=FORMAS_ESPECIE, null=True, blank=True, verbose_name="forma"
    )
    densidad_madera_g_cm3 = models.DecimalField(
        max_digits=DIGITOS_DENSIDAD_MADERA,
        decimal_places=DECIMALES_DENSIDAD_MADERA,
        null=True,
        blank=True,
        verbose_name="densidad de la madera (g/cm³)",
    )
    fuente_densidad = models.TextField(null=True, blank=True, verbose_name="fuente de la densidad")
    beneficios = models.TextField(
        blank=True, default="", help_text="Un beneficio por línea.", verbose_name="beneficios"
    )
    dato_curioso = models.TextField(null=True, blank=True, verbose_name="dato curioso")
    cuidados = models.TextField(null=True, blank=True, verbose_name="cuidados")
    fuente_ficha = models.TextField(
        blank=True,
        default="",
        help_text="De dónde sale el texto de la ficha.",
        verbose_name="fuente de la ficha",
    )
    historia = models.TextField(null=True, blank=True, verbose_name="historia")
    datos_curiosos = models.TextField(
        blank=True,
        default="",
        help_text="Un dato curioso por línea.",
        verbose_name="datos curiosos",
    )
    confianza_ficha = models.CharField(
        max_length=LARGO_TEXTO,
        choices=CONFIANZAS_FICHA,
        null=True,
        blank=True,
        verbose_name="confianza de la ficha",
        help_text="Qué tan firme es el contenido. Solo se ve en el panel.",
    )
    notas_revision = models.TextField(
        blank=True,
        default="",
        help_text="Avisos internos para quien revise la ficha. Nunca salen en la cartilla.",
        verbose_name="notas de revisión",
    )
    ficha_publicada = models.BooleanField(
        default=False,
        verbose_name="ficha publicada",
        help_text="La ficha de especie sale en la cartilla solo si está publicada.",
    )
    publicacion_provisional = models.BooleanField(
        default=False,
        verbose_name="publicar aunque la confianza sea baja",
        help_text="Marca explícita para publicar una ficha de confianza baja (provisional).",
    )
    revisada = models.BooleanField(default=True, verbose_name="revisada")
    history = HistoricalRecords()

    class Meta:
        ordering = ["nombre_cientifico"]
        verbose_name = "especie"
        verbose_name_plural = "especies"
        constraints = [
            models.CheckConstraint(
                condition=Q(ficha_publicada=False)
                | (
                    ~Q(fuente_ficha="")
                    & Q(nombre_comun__isnull=False)
                    & (
                        ~Q(beneficios="")
                        | (Q(historia__isnull=False) & ~Q(historia=""))
                        | ~Q(datos_curiosos="")
                    )
                ),
                name="especie_ficha_publicada_completa",
            ),
            models.CheckConstraint(
                condition=Q(ficha_publicada=False)
                | ~Q(confianza_ficha=CONFIANZA_BAJA)
                | Q(publicacion_provisional=True),
                name="especie_confianza_baja_se_publica_a_proposito",
            ),
        ]

    def clean(self):
        """Los textos opcionales vacíos van como null y la ficha publicada va completa."""
        super().clean()
        for campo in ("nombre_comun", "familia", "forma", "fuente_densidad"):
            setattr(self, campo, (getattr(self, campo) or "").strip() or None)
        self.dato_curioso = (self.dato_curioso or "").strip() or None
        self.cuidados = (self.cuidados or "").strip() or None
        self.historia = (self.historia or "").strip() or None
        con_texto = self.beneficios.strip() or self.historia or self.datos_curiosos.strip()
        completa = self.nombre_comun and self.fuente_ficha.strip() and con_texto
        if self.ficha_publicada and not completa:
            raise ValidationError({"ficha_publicada": MENSAJE_FICHA_PUBLICADA_INCOMPLETA})
        a_proposito = self.publicacion_provisional
        if self.ficha_publicada and self.confianza_ficha == CONFIANZA_BAJA and not a_proposito:
            raise ValidationError({"publicacion_provisional": MENSAJE_CONFIANZA_BAJA_SIN_MARCA})

    def __str__(self):
        if self.nombre_comun:
            return f"{self.nombre_cientifico} ({self.nombre_comun})"
        return self.nombre_cientifico
