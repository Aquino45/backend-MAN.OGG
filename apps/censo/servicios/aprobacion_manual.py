"""Aprobar a mano un árbol en revisión, o enviar a revisión uno publicado, con su constancia.

Cada acción guarda quién, cuándo y por qué en los campos del árbol y en su historial. Los
motivos con que estaba en revisión no se pierden: pasan a `motivos_aprobados`.
"""

import re
from collections import Counter

from django.utils import timezone

from apps.censo.servicios.huella_registro import descartar_aprobacion, huella_de
from apps.core.normalizacion import lineas_de
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from config.constantes.general import SEPARADOR_DE_LINEAS
from config.constantes.revision_manual import (
    FORMATO_MOTIVO_MANUAL,
    MOTIVO_HISTORIAL_APROBACION,
    MOTIVO_HISTORIAL_ENVIO,
)

CAMPOS_QUE_GUARDAN = [
    "estado_registro",
    "motivos_revision",
    "aprobado_en",
    "aprobado_por",
    "huella_aprobacion",
    "motivos_aprobados",
    "motivo_revision_manual",
]


def aprobar(arbol, usuario):
    """Publica un árbol en revisión; sus motivos pasan a `motivos_aprobados` con quién y cuándo."""
    if arbol.estado_registro != ESTADO_REGISTRO_EN_REVISION:
        raise ValueError(f"{arbol.codigo} no está en revisión.")
    activos = lineas_de(arbol.motivos_revision)
    arbol.motivos_aprobados = SEPARADOR_DE_LINEAS.join(activos)
    arbol.motivos_revision = ""
    arbol.motivo_revision_manual = ""
    arbol.estado_registro = ESTADO_REGISTRO_PUBLICADO
    arbol.aprobado_en, arbol.aprobado_por = timezone.now(), usuario
    arbol.huella_aprobacion = huella_de(arbol)
    _guardar(arbol, usuario, MOTIVO_HISTORIAL_APROBACION.format(activos=len(activos)))


def enviar_a_revision(arbol, usuario, motivo):
    """Manda a revisión un árbol publicado con un motivo manual; descarta su aprobación."""
    motivo = (motivo or "").strip()
    if arbol.estado_registro != ESTADO_REGISTRO_PUBLICADO:
        raise ValueError(f"{arbol.codigo} no está publicado.")
    if not motivo:
        raise ValueError("Falta el motivo.")
    descartar_aprobacion(arbol)
    arbol.motivo_revision_manual = motivo
    arbol.estado_registro = ESTADO_REGISTRO_EN_REVISION
    arbol.motivos_revision = FORMATO_MOTIVO_MANUAL.format(motivo=motivo)
    _guardar(arbol, usuario, MOTIVO_HISTORIAL_ENVIO)


def categorias_de_motivos(arboles):
    """`(con_motivos, Counter)`: cuántos árboles traen motivos y cuántos hay de cada clase."""
    clases, con_motivos = Counter(), 0
    for arbol in arboles:
        lineas = lineas_de(arbol.motivos_revision)
        con_motivos += bool(lineas)
        clases.update({_clase_de(linea) for linea in lineas})
    return con_motivos, clases


def _clase_de(motivo):
    """El motivo sin los números ni los códigos, para contar los parecidos juntos."""
    sin_codigos = re.sub(r"\bS\d+-\w+", "S0X-AXXX", motivo)
    return re.sub(r"\d+(?:[.,]\d+)?", "N", sin_codigos)


def _guardar(arbol, usuario, razon):
    arbol._history_user = usuario
    arbol._change_reason = razon
    arbol.save(update_fields=CAMPOS_QUE_GUARDAN)
