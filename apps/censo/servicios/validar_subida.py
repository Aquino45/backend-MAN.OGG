"""Comprobar la planilla subida antes de abrirla: tiene que ser un libro de Excel de verdad.

Un `.xlsx` es un ZIP con piezas conocidas. Aquí solo se mira el índice del ZIP, sin descomprimir
ni interpretar nada: así un archivo cualquiera con la extensión cambiada, un libro con macros o
una «bomba» comprimida se rechazan antes de que openpyxl los abra. No toca la BD.
"""

import zipfile
from io import BytesIO

from config.constantes.carga import (
    MENSAJE_CARGA_CON_MACROS,
    MENSAJE_CARGA_MUY_GRANDE_AL_ABRIR,
    MENSAJE_CARGA_NO_ES_EXCEL,
    PIEZA_DE_MACROS,
    PIEZAS_DE_UN_LIBRO_DE_EXCEL,
    TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES,
)
from config.constantes.general import BYTES_POR_MB


def validar_libro_de_excel(contenido, nombre):
    """Lanza ValueError, con un mensaje para la persona, si `contenido` no es un `.xlsx` aceptable.

    Se rechaza lo que no es un ZIP con las piezas de un libro de Excel, lo que trae macros y lo
    que al descomprimirse pasaría del tope. El tamaño sale de lo que declara el índice del ZIP,
    que es también lo máximo que se llega a leer de cada pieza.
    """
    try:
        with zipfile.ZipFile(BytesIO(contenido)) as libro:
            piezas = libro.infolist()
    except (zipfile.BadZipFile, ValueError, OSError) as error:
        raise ValueError(MENSAJE_CARGA_NO_ES_EXCEL.format(nombre=nombre)) from error
    nombres = {pieza.filename for pieza in piezas}
    if not PIEZAS_DE_UN_LIBRO_DE_EXCEL <= nombres:
        raise ValueError(MENSAJE_CARGA_NO_ES_EXCEL.format(nombre=nombre))
    if any(nombre_de_pieza.rsplit("/", 1)[-1] == PIEZA_DE_MACROS for nombre_de_pieza in nombres):
        raise ValueError(MENSAJE_CARGA_CON_MACROS)
    if sum(pieza.file_size for pieza in piezas) > TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES:
        maximo_mb = TAMANO_MAXIMO_DESCOMPRIMIDO_BYTES / BYTES_POR_MB
        raise ValueError(MENSAJE_CARGA_MUY_GRANDE_AL_ABRIR.format(maximo_mb=maximo_mb))
