"""Etiquetas de plantilla: llevan a las plantillas de core los textos que viven en constantes."""

from django import template

from config.constantes.seguridad import (
    INDICACION_BLOQUEO_ANTES,
    INDICACION_BLOQUEO_DESPUES,
    MENSAJE_BLOQUEO,
    SEGUNDOS_POR_MINUTO,
    TITULO_BLOQUEO,
)

register = template.Library()


@register.simple_tag
def textos_bloqueo():
    """Los textos de la pantalla de bloqueo del acceso al panel."""
    return {
        "titulo": TITULO_BLOQUEO,
        "mensaje": MENSAJE_BLOQUEO,
        "antes": INDICACION_BLOQUEO_ANTES,
        "despues": INDICACION_BLOQUEO_DESPUES,
        "segundos_por_minuto": SEGUNDOS_POR_MINUTO,
    }
