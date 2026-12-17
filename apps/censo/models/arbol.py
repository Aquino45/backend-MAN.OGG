# ruff: noqa: DJ001
# DJ001 desactivado a propósito: el contrato distingue null («Sin dato») de texto vacío,
# así que los textos opcionales usan null=True y nunca guardan "".
"""El árbol del censo: `Arbol`, sus managers (vigentes y papelera) y la vista `ArbolEnPapelera`."""

from uuid import uuid4

from django.conf import settings
from django.contrib.gis.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator, RegexValidator
from django.db.models import Q
from simple_history.models import HistoricalRecords

from apps.censo.models.brigadas import GrupoBrigada
from apps.censo.models.campos import (
    LARGO_CODIGO,
    medida,
    texto_opcional,
    valor_del_catalogo,
)
from apps.censo.models.especies import Especie
from apps.censo.models.sector import Sector
from config.constantes.calidad import (
    ESTADO_REGISTRO_EN_REVISION,
    ESTADOS_REGISTRO,
    ETIQUETA_CO2_SIMULADO,
)
from config.constantes.general import (
    LARGO_TEXTO,
    PATRON_CODIGO_ARBOL,
    SRID_UTM_CENSO,
    TOPE_DESTACADOS_POR_SECTOR,
)
from config.constantes.mapa import (
    ETIQUETA_FECHA_UBICACION_EDITADA,
    ETIQUETA_UBICACION_EDITADA_EN_PANEL,
)
from config.constantes.panel import MENSAJE_CODIGO_EN_PAPELERA


class ArbolesVigentes(models.Manager):
    """Solo los árboles que no están en la papelera: es lo que ve la API pública."""

    def get_queryset(self):
        return super().get_queryset().filter(eliminado_en__isnull=True)


class ArbolesEnPapelera(models.Manager):
    """Solo los árboles que están en la papelera."""

    def get_queryset(self):
        return super().get_queryset().filter(eliminado_en__isnull=False)


class Arbol(models.Model):
    """Un árbol del censo, con su ubicación UTM y su trazabilidad (`fuente`).

    Un árbol nunca se borra por error: va a la papelera (`eliminado_en`, `eliminado_por` y
    `motivo_eliminacion`) y puede restaurarse. `objects` trae solo los vigentes; `todos`, también
    los de la papelera. Cada cambio queda en `history`.

    `estado_registro` y `motivos_revision` los pone la regla de calidad (nunca se editan a mano):
    un árbol nuevo nace «en revisión» y solo sale en la API cuando la regla lo publica.

    Un editor puede aprobar a mano un árbol en revisión (`aprobado_en`, `aprobado_por`,
    `motivos_aprobados`) o enviar a revisión uno publicado (`motivo_revision_manual`). La
    aprobación vale mientras no cambien los datos que mira la regla (`huella_aprobacion`).

    `co2_simulado` dice que el CO₂ es una estimación que se reemplazará por el dato real. El CO₂
    de la planilla es dato real, así que entra en falso; sin ningún CO₂ también queda en falso
    (lo asegura la regla de calidad).

    `ubicacion_editada_en_panel` dice que alguien corrigió la ubicación a mano en el panel (y
    `fecha_ubicacion_editada` cuándo): mientras esté activa, la planilla no la pisa.

    El nombre, el origen y la ficha salen de su `especie`; la brigada, de su `grupo`. Los estados
    son valores del catálogo. Lo que la planilla trajo y no se pudo resolver (o llegó con otro
    nombre) queda en `valores_originales`, por campo.

    El `uid` identifica al árbol para siempre, aunque su `codigo` se corrija. La administración
    del censo puede destacar árboles de un sector, con un motivo y hasta un tope por sector.
    """

    codigo = models.CharField(
        max_length=LARGO_CODIGO,
        unique=True,
        validators=[RegexValidator(PATRON_CODIGO_ARBOL)],
        verbose_name="código",
    )
    uid = models.UUIDField(
        default=uuid4, unique=True, editable=False, verbose_name="identificador único"
    )
    sector = models.ForeignKey(
        Sector, on_delete=models.PROTECT, related_name="arboles", verbose_name="sector"
    )
    fecha_registro = models.DateField(null=True, blank=True, verbose_name="fecha de registro")
    especie = models.ForeignKey(
        Especie,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="arboles",
        verbose_name="especie",
    )
    grupo = models.ForeignKey(
        GrupoBrigada,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="arboles",
        verbose_name="grupo de la brigada",
    )
    tipo_individuo = valor_del_catalogo("tipo_individuo", "tipo de individuo")
    identificacion = valor_del_catalogo("identificacion", "identificación")
    condicion_conservacion = valor_del_catalogo(
        "condicion_conservacion", "condición de conservación"
    )
    ubicacion = models.PointField(
        srid=SRID_UTM_CENSO, null=True, blank=True, verbose_name="ubicación"
    )
    ubicacion_editada_en_panel = models.BooleanField(
        default=False, verbose_name=ETIQUETA_UBICACION_EDITADA_EN_PANEL
    )
    fecha_ubicacion_editada = models.DateTimeField(
        null=True, blank=True, verbose_name=ETIQUETA_FECHA_UBICACION_EDITADA
    )
    altura_total_m = medida("altura total (m)")
    dap_cm = medida("DAP (cm)")
    copa_ns_m = medida("copa norte-sur (m)")
    copa_eo_m = medida("copa este-oeste (m)")
    co2_almacenado_kg = medida("CO₂ almacenado (kg)")
    co2_captura_anual_kg = medida("CO₂ capturado por año (kg)")
    co2_simulado = models.BooleanField(default=False, verbose_name=ETIQUETA_CO2_SIMULADO)
    estado_general = valor_del_catalogo("estado_general", "estado general")
    estado_copa = valor_del_catalogo("estado_copa", "estado de la copa")
    tronco_danos = valor_del_catalogo("tronco_danos", "daños del tronco")
    raices_base = valor_del_catalogo("raices_base", "raíces y base")
    interferencia_entorno = valor_del_catalogo("interferencia_entorno", "interferencia del entorno")
    foto_archivo = texto_opcional("archivo de la foto")
    foto_detalle_archivo = texto_opcional("archivo de la foto de detalle")
    observaciones = models.TextField(null=True, blank=True, verbose_name="observaciones")
    valores_originales = models.JSONField(
        default=dict, blank=True, verbose_name="valores originales de la planilla"
    )
    fuente = models.TextField(validators=[MinLengthValidator(1)], verbose_name="fuente")
    fila_origen = models.PositiveIntegerField(null=True, blank=True, verbose_name="fila de origen")
    hoja_origen = models.CharField(
        max_length=LARGO_TEXTO,
        null=True,
        blank=True,
        editable=False,
        verbose_name="hoja de origen",
        help_text=(
            "La hoja de la planilla de donde salió el árbol; la hoja de los muertos los marca."
        ),
    )
    es_muerto = models.BooleanField(
        default=False,
        db_index=True,
        editable=False,
        verbose_name="muerto",
        help_text=(
            "Lo calcula la regla de calidad: tipo «Muerto» o árbol de la hoja de los muertos."
        ),
    )
    destacado = models.BooleanField(default=False, verbose_name="destacado")
    motivo_destacado = models.TextField(null=True, blank=True, verbose_name="motivo del destacado")
    estado_registro = models.CharField(
        max_length=LARGO_TEXTO,
        choices=ESTADOS_REGISTRO,
        default=ESTADO_REGISTRO_EN_REVISION,
        editable=False,
        verbose_name="estado del registro",
    )
    motivos_revision = models.TextField(
        blank=True, default="", editable=False, verbose_name="motivos de la revisión"
    )
    aprobado_en = models.DateTimeField(
        null=True, blank=True, editable=False, verbose_name="aprobado a mano el"
    )
    aprobado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="arboles_aprobados",
        verbose_name="aprobado a mano por",
    )
    huella_aprobacion = models.CharField(
        max_length=64,
        blank=True,
        default="",
        editable=False,
        verbose_name="huella de la aprobación",
    )
    motivos_aprobados = models.TextField(
        blank=True, default="", editable=False, verbose_name="motivos que tenía al aprobarse"
    )
    motivo_revision_manual = models.TextField(
        blank=True, default="", editable=False, verbose_name="motivo de la revisión manual"
    )
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name="creado el")
    actualizado_en = models.DateTimeField(auto_now=True, verbose_name="actualizado el")
    eliminado_en = models.DateTimeField(null=True, blank=True, verbose_name="eliminado el")
    eliminado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="arboles_eliminados",
        verbose_name="eliminado por",
    )
    motivo_eliminacion = models.TextField(
        null=True, blank=True, verbose_name="motivo de la eliminación"
    )

    objects = ArbolesVigentes()  # primero: es el manager por defecto (admin, formularios, API)
    todos = models.Manager()
    history = HistoricalRecords()

    class Meta:
        ordering = ["codigo"]
        verbose_name = "árbol"
        verbose_name_plural = "árboles"
        constraints = [
            models.CheckConstraint(condition=~Q(fuente=""), name="arbol_fuente_no_vacia"),
        ]

    def clean(self):
        """El código no choca con la papelera y un destacado cabe en el tope.

        El motivo de un destacado es opcional: vacío se guarda como null. Un árbol que está en la
        papelera no cuenta para el tope de su sector.
        """
        super().clean()
        self._validar_codigo_fuera_de_la_papelera()
        motivo = (self.motivo_destacado or "").strip() or None
        self.motivo_destacado = motivo if self.destacado else None
        if not self.destacado or self.eliminado_en is not None:
            return
        otros_destacados = Arbol.objects.filter(sector_id=self.sector_id, destacado=True).exclude(
            pk=self.pk
        )
        if otros_destacados.count() >= TOPE_DESTACADOS_POR_SECTOR:
            codigos = ", ".join(
                otros_destacados.order_by("codigo").values_list("codigo", flat=True)
            )
            raise ValidationError(
                {
                    "destacado": (
                        f"Cada sector admite hasta {TOPE_DESTACADOS_POR_SECTOR} árboles "
                        f"destacados. Ya están destacados: {codigos}."
                    )
                }
            )

    def _validar_codigo_fuera_de_la_papelera(self):
        """El código es único también contra la papelera (Django solo mira los vigentes)."""
        en_papelera = Arbol.todos.filter(codigo=self.codigo, eliminado_en__isnull=False)
        if self.codigo and en_papelera.exclude(pk=self.pk).exists():
            raise ValidationError({"codigo": MENSAJE_CODIGO_EN_PAPELERA.format(codigo=self.codigo)})

    def __str__(self):
        nombre_comun = self.especie.nombre_comun if self.especie else None
        return f"{self.codigo} · {nombre_comun}" if nombre_comun else self.codigo


class ArbolEnPapelera(Arbol):
    """Vista de la papelera en el panel: los mismos árboles, pero solo los eliminados."""

    objects = ArbolesEnPapelera()

    class Meta:
        proxy = True
        verbose_name = "árbol en la papelera"
        verbose_name_plural = "papelera de árboles"
