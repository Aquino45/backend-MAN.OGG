"""Constantes de las fotos de los árboles."""

CARPETA_MEDIOS = "media"
"""Carpeta de archivos subidos, en la raíz del repo e ignorada por git."""

URL_MEDIOS = "/media/"

CARPETA_FOTOS = "fotos-arboles"
"""Subcarpeta pública de los medios: lo único que se sirve."""

EXTENSION_FOTO = ".webp"
SUFIJO_MINIATURA = "-mini"

VERSION_COMPLETA = {"lado_px": 1200, "calidad": 75, "peso_maximo_bytes": 250_000}
VERSION_MINIATURA = {"lado_px": 400, "calidad": 70, "peso_maximo_bytes": 40_000}

CALIDAD_MINIMA = 50
"""Si una foto pesa más que su tope, la calidad baja de a `PASO_CALIDAD` hasta este piso."""

PASO_CALIDAD = 5

REDUCCION_DE_LADO = 0.9
"""Si ni con la calidad mínima entra en su tope, el lado se reduce a esta fracción y se repite."""

COLUMNAS_MANIFIESTO = ("codigo", "archivo", "incluir", "conservar_alto")
"""`conservar_alto`: fracción del alto que se mantiene desde arriba (corta sellos); vacío = toda."""

VALOR_INCLUIR = "si"
VALOR_EXCLUIR = "no"
