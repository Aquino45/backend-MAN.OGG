"""Configuración de la app core."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"

    def ready(self):
        """Conecta los chequeos de despliegue y el registro de accesos."""
        from apps.core import accesos, chequeos  # noqa: F401
