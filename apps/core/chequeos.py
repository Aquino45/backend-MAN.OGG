"""Chequeos propios de `check --deploy`."""

from django.conf import settings
from django.core.checks import Warning as Aviso
from django.core.checks import register

from config.constantes.seguridad import (
    AVISO_RUTA_ADMIN,
    ID_CHEQUEO_RUTA_ADMIN,
    RUTA_ADMIN_POR_DEFECTO,
    SUGERENCIA_RUTA_ADMIN,
)


@register(deploy=True)
def avisar_ruta_de_admin_por_defecto(app_configs, **kwargs):
    """Avisa si el panel está en `admin/`, el nombre que buscan los robots."""
    if settings.ADMIN_RUTA == RUTA_ADMIN_POR_DEFECTO:
        return [Aviso(AVISO_RUTA_ADMIN, hint=SUGERENCIA_RUTA_ADMIN, id=ID_CHEQUEO_RUTA_ADMIN)]
    return []
