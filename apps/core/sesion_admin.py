"""Sesión de administración de la API: un token firmado que vence, para las cuentas del panel.

No se guarda nada en la base: el token lleva la cuenta y la huella de su clave, firmadas con
`SECRET_KEY`. Deja de valer al vencer, al cambiar la clave o al perder la cuenta su acceso.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import signing
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import NotAuthenticated, PermissionDenied

from apps.core.seguridad import SoloLectura
from config.constantes.permisos import PERMISO_VER_ARBOLES
from config.constantes.seguridad import (
    ESQUEMA_DEL_TOKEN,
    MENSAJE_SIN_ACCESO_DE_ADMIN,
    MENSAJE_SIN_SESION_DE_ADMIN,
    MINUTOS_DE_SESION_DE_ADMIN_API,
    SAL_DEL_TOKEN_DE_ADMIN,
)

DURACION = timedelta(minutes=MINUTOS_DE_SESION_DE_ADMIN_API)


def es_admin(usuario):
    """True si la cuenta está activa, entra al panel y puede ver los árboles."""
    return bool(
        usuario and usuario.is_active and usuario.is_staff and usuario.has_perm(PERMISO_VER_ARBOLES)
    )


def crear_token(usuario):
    """El token de la cuenta y el momento en que vence."""
    datos = {"cuenta": usuario.pk, "huella": usuario.get_session_auth_hash()}
    token = signing.dumps(datos, salt=SAL_DEL_TOKEN_DE_ADMIN)
    return token, timezone.now() + DURACION


def usuario_del_token(token):
    """La cuenta del token, o `None` si está alterado, venció o la cuenta ya no es la misma."""
    try:
        datos = signing.loads(token, salt=SAL_DEL_TOKEN_DE_ADMIN, max_age=DURACION)
    except signing.BadSignature:
        return None
    usuario = get_user_model().objects.filter(pk=datos["cuenta"], is_active=True).first()
    if usuario is None:
        return None
    if not constant_time_compare(datos["huella"], usuario.get_session_auth_hash()):
        return None
    return usuario


def usuario_del_encabezado(request):
    """La cuenta del encabezado `Authorization`, o `None` si no trae un token que valga."""
    partes = get_authorization_header(request).split()
    if len(partes) != 2 or partes[0].lower() != ESQUEMA_DEL_TOKEN.lower().encode():
        return None
    return usuario_del_token(partes[1].decode("latin-1"))


class AutenticacionPorToken(BaseAuthentication):
    """Identifica por el token; uno que no vale se trata como si no hubiera ninguno."""

    def authenticate(self, request):
        usuario = usuario_del_encabezado(request)
        return None if usuario is None else (usuario, None)

    def authenticate_header(self, request):
        return ESQUEMA_DEL_TOKEN


class SoloAdmin(SoloLectura):
    """Solo lectura y solo admin: escribir es 405; sin sesión, 401; sin acceso, 403."""

    def has_permission(self, request, view):
        super().has_permission(request, view)
        if request.user is None:
            raise NotAuthenticated(MENSAJE_SIN_SESION_DE_ADMIN)
        if not es_admin(request.user):
            raise PermissionDenied(MENSAJE_SIN_ACCESO_DE_ADMIN)
        return True
