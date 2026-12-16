"""Vistas de la app core. Delgadas: solo comprueban y responden."""

from django.contrib.auth import authenticate
from django.contrib.auth.signals import user_logged_in
from django.db import OperationalError, connection
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import PermissionDenied, Throttled
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.core.api.serializers import CredencialesSerializer
from apps.core.sesion_admin import crear_token, es_admin, usuario_del_encabezado
from config.constantes.seguridad import (
    ESQUEMA_DEL_TOKEN,
    MENSAJE_CREDENCIALES_INCORRECTAS,
    MENSAJE_DEMASIADOS_INTENTOS,
    MENSAJE_SIN_ACCESO_DE_ADMIN,
)


@api_view(["GET"])
def salud(request):
    """Confirma que la API y la base de datos PostGIS responden."""
    try:
        with connection.cursor():
            version_postgis = connection.ops.postgis_version()
    except OperationalError:
        return Response(
            {"estado": "error", "base_de_datos": "sin conexión"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"estado": "ok", "base_de_datos": "ok", "postgis": version_postgis})


@never_cache
@api_view(["GET", "POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sesion_admin(request):
    """GET: si la sesión es de admin. POST: entrar con una cuenta del panel y recibir un token."""
    if request.method == "POST":
        return _iniciar_sesion(request)
    usuario = usuario_del_encabezado(request)
    admin = es_admin(usuario)
    return Response({"es_admin": admin, "usuario": usuario.get_username() if admin else None})


def _iniciar_sesion(request):
    """Comprueba las credenciales como el panel: mismo bloqueo por intentos y mismo registro."""
    credenciales = CredencialesSerializer(data=request.data)
    credenciales.is_valid(raise_exception=True)
    pedido = request._request
    usuario = authenticate(
        pedido,
        username=credenciales.validated_data["usuario"],
        password=credenciales.validated_data["clave"],
    )
    if getattr(pedido, "axes_locked_out", False):
        # Sin esto, el middleware de axes cambia la respuesta por la pantalla HTML del panel.
        pedido.axes_locked_out = False
        raise Throttled(detail=MENSAJE_DEMASIADOS_INTENTOS)
    if usuario is None:
        return Response(
            {"detail": MENSAJE_CREDENCIALES_INCORRECTAS},
            status=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": ESQUEMA_DEL_TOKEN},
        )
    if not es_admin(usuario):
        raise PermissionDenied(MENSAJE_SIN_ACCESO_DE_ADMIN)
    # Reinicia la cuenta de intentos, anota el ingreso y fecha `last_login`, como en el panel.
    user_logged_in.send(sender=usuario.__class__, request=pedido, user=usuario)
    token, expira_en = crear_token(usuario)
    return Response({"token": token, "expira_en": expira_en, "usuario": usuario.get_username()})
