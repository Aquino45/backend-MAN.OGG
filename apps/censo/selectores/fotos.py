"""Lectura de las fotos publicadas: lo que `importar_fotos` dejó en los medios."""

from pathlib import Path

from django.conf import settings

from config.constantes.fotos import CARPETA_FOTOS, EXTENSION_FOTO, SUFIJO_MINIATURA


def fotos_de_arboles():
    """Las fotos publicadas, por `uid`: `{uid: {"foto": ruta, "miniatura": ruta}}`.

    Un árbol entra solo si tiene los dos archivos en los medios (los deja `importar_fotos`).
    """
    carpeta = Path(settings.MEDIA_ROOT) / CARPETA_FOTOS
    nombres = {ruta.name for ruta in carpeta.glob(f"*{EXTENSION_FOTO}")}
    base = f"{settings.MEDIA_URL}{CARPETA_FOTOS}/"
    fotos = {}
    for nombre in nombres:
        uid = nombre.removesuffix(EXTENSION_FOTO)
        miniatura = f"{uid}{SUFIJO_MINIATURA}{EXTENSION_FOTO}"
        if miniatura in nombres:
            fotos[uid] = {"foto": base + nombre, "miniatura": base + miniatura}
    return fotos
