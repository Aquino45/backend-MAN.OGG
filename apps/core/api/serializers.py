"""Entradas de la app core."""

from rest_framework import serializers

from config.constantes.seguridad import (
    LARGO_MAXIMO_DE_CLAVE,
    LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO,
)


class CredencialesSerializer(serializers.Serializer):
    """Usuario y clave de una cuenta del panel; la clave se toma tal cual, sin recortar."""

    usuario = serializers.CharField(max_length=LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO)
    clave = serializers.CharField(max_length=LARGO_MAXIMO_DE_CLAVE, trim_whitespace=False)
