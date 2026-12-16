"""Rutas de la app core."""

from django.urls import path

from apps.core.api.views import salud, sesion_admin

urlpatterns = [
    path("salud", salud, name="salud"),
    path("admin/sesion", sesion_admin, name="sesion-admin"),
]
