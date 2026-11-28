"""Registro de accesos al panel: una línea por ingreso, intento fallido o salida.

Solo se anotan el usuario y la IP; la contraseña y el cuerpo del pedido nunca se leen.
"""

import logging

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from config.constantes.seguridad import (
    MENSAJE_INGRESO_CORRECTO,
    MENSAJE_INGRESO_FALLIDO,
    MENSAJE_SALIDA,
    NOMBRE_REGISTRO_ACCESOS,
    VALOR_DESCONOCIDO,
)

registro = logging.getLogger(NOMBRE_REGISTRO_ACCESOS)


def _ip(request):
    """IP de quien hace el pedido; si hay proxies de confianza, `ipware` la deduce."""
    if request is None:
        return VALOR_DESCONOCIDO
    return getattr(request, "axes_ip_address", None) or request.META.get(
        "REMOTE_ADDR", VALOR_DESCONOCIDO
    )


@receiver(user_logged_in)
def anotar_ingreso(sender, request, user, **kwargs):
    registro.info(MENSAJE_INGRESO_CORRECTO, user.get_username(), _ip(request))


@receiver(user_login_failed)
def anotar_ingreso_fallido(sender, credentials, request=None, **kwargs):
    usuario = (credentials or {}).get("username") or VALOR_DESCONOCIDO
    registro.warning(MENSAJE_INGRESO_FALLIDO, usuario, _ip(request))


@receiver(user_logged_out)
def anotar_salida(sender, request, user, **kwargs):
    nombre = user.get_username() if user is not None else VALOR_DESCONOCIDO
    registro.info(MENSAJE_SALIDA, nombre, _ip(request))
