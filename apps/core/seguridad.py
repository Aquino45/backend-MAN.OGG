"""Seguridad por defecto de la API: solo lectura y límite de peticiones para anónimos."""

from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.throttling import AnonRateThrottle

from config.constantes.seguridad import (
    AMBITO_LIMITE_DETALLE,
    AMBITO_LIMITE_LISTA,
    TERMINO_RUTA_DETALLE,
)


class SoloLectura(BasePermission):
    """Deja pasar solo GET, HEAD y OPTIONS; a cualquier escritura responde 405."""

    message = "La API es de solo lectura."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        raise MethodNotAllowed(request.method, detail=self.message)


class LimiteAnonimo(AnonRateThrottle):
    """Limita las peticiones por IP; la tasa sale de `API_LIMITE_ANONIMO` en el `.env`."""

    scope = "anonimo"


class LimitePorTipoDeRuta(AnonRateThrottle):
    """Límite por IP según el tipo de ruta: «detalle» si termina en un parámetro, «lista» si no.

    Las tasas salen de `API_LIMITE_LISTA` y `API_LIMITE_DETALLE` en el `.env`; cada ámbito
    cuenta aparte.
    """

    def __init__(self):
        """El ámbito y la tasa se eligen con cada pedido, cuando ya se conoce la ruta."""

    def allow_request(self, request, view):
        ruta = getattr(request.resolver_match, "route", "") or ""
        self.scope = (
            AMBITO_LIMITE_DETALLE if ruta.endswith(TERMINO_RUTA_DETALLE) else AMBITO_LIMITE_LISTA
        )
        self.rate = self.get_rate()
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return super().allow_request(request, view)
