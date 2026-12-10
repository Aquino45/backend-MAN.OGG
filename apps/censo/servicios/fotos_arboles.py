"""Importa las fotos aprobadas de los árboles a los medios, según un manifiesto `.csv`.

La carpeta de fotos queda igual al manifiesto: lo que ya no está incluido se retira. Se valida
todo antes de escribir, así un manifiesto con un error no cambia nada. No toca la base de datos.
"""

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from apps.censo.models import Arbol
from config.constantes.fotos import (
    CALIDAD_MINIMA,
    CARPETA_FOTOS,
    COLUMNAS_MANIFIESTO,
    EXTENSION_FOTO,
    PASO_CALIDAD,
    REDUCCION_DE_LADO,
    SUFIJO_MINIATURA,
    VALOR_EXCLUIR,
    VALOR_INCLUIR,
    VERSION_COMPLETA,
    VERSION_MINIATURA,
)


@dataclass
class Reporte:
    publicadas: int = 0
    excluidas: int = 0
    retiradas: int = 0
    peso_total_bytes: int = 0


@dataclass
class _Pedido:
    uid: str
    origen: Path
    conservar_alto: float


def importar_fotos(manifiesto, originales, seco=False):
    """Escribe las fotos incluidas y retira las demás. Con `seco` solo cuenta.

    Lanza `ValueError` (con el número de fila) si el manifiesto tiene un error.
    """
    pedidos, excluidas = _leer_manifiesto(Path(manifiesto), Path(originales).resolve())
    reporte = Reporte(publicadas=len(pedidos), excluidas=excluidas)
    carpeta = Path(settings.MEDIA_ROOT) / CARPETA_FOTOS

    archivos = {}
    for pedido in pedidos:
        completa, miniatura = _convertir(pedido)
        archivos[f"{pedido.uid}{EXTENSION_FOTO}"] = completa
        archivos[f"{pedido.uid}{SUFIJO_MINIATURA}{EXTENSION_FOTO}"] = miniatura
    reporte.peso_total_bytes = sum(len(contenido) for contenido in archivos.values())

    sobrantes = [ruta for ruta in carpeta.glob(f"*{EXTENSION_FOTO}") if ruta.name not in archivos]
    reporte.retiradas = len(sobrantes)
    if seco:
        return reporte

    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in archivos.items():
        (carpeta / nombre).write_bytes(contenido)
    for ruta in sobrantes:
        ruta.unlink()
    return reporte


def _leer_manifiesto(manifiesto, originales):
    if not manifiesto.is_file():
        raise ValueError(f"No existe el manifiesto {manifiesto}")
    with manifiesto.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        faltan = set(COLUMNAS_MANIFIESTO) - set(lector.fieldnames or [])
        if faltan:
            raise ValueError(f"Al manifiesto le faltan columnas: {', '.join(sorted(faltan))}")
        filas = list(lector)

    pedidos, excluidas, codigos = [], 0, set()
    for numero, fila in enumerate(filas, start=2):
        incluir = (fila["incluir"] or "").strip().lower()
        if incluir == VALOR_EXCLUIR:
            excluidas += 1
            continue
        try:
            if incluir != VALOR_INCLUIR:
                raise ValueError(f"«incluir» debe ser {VALOR_INCLUIR} o {VALOR_EXCLUIR}")
            pedidos.append(_validar_fila(fila, originales, codigos))
        except ValueError as error:
            raise ValueError(f"{manifiesto.name}, fila {numero}: {error}") from error
    return pedidos, excluidas


def _validar_fila(fila, originales, codigos):
    codigo = fila["codigo"].strip()
    if codigo in codigos:
        raise ValueError(f"el árbol {codigo} está incluido dos veces")
    codigos.add(codigo)
    arbol = Arbol.objects.filter(codigo=codigo).only("uid").first()
    if arbol is None:
        raise ValueError(f"no existe el árbol {codigo}")
    origen = (originales / fila["archivo"].strip()).resolve()
    if not origen.is_relative_to(originales) or not origen.is_file():
        raise ValueError(f"no existe el archivo «{fila['archivo']}» en la carpeta de originales")
    conservar = float((fila["conservar_alto"] or "").strip() or 1)
    if not 0 < conservar <= 1:
        raise ValueError("«conservar_alto» va de 0 a 1")
    return _Pedido(uid=str(arbol.uid), origen=origen, conservar_alto=conservar)


def _convertir(pedido):
    """(foto completa, miniatura) en WebP, derechas, en sRGB, recortadas y sin metadatos."""
    # Pillow solo hace falta para importar: la API sirve las fotos sin cargarlo
    from PIL import Image, ImageCms, ImageOps

    with Image.open(pedido.origen) as original:
        perfil = original.info.get("icc_profile")
        imagen = ImageOps.exif_transpose(original).convert("RGB")
    if perfil:
        imagen = ImageCms.profileToProfile(
            imagen,
            ImageCms.ImageCmsProfile(io.BytesIO(perfil)),
            ImageCms.createProfile("sRGB"),
            outputMode="RGB",
        )
    imagen = imagen.crop((0, 0, imagen.width, int(imagen.height * pedido.conservar_alto)))
    limpia = Image.new("RGB", imagen.size)
    limpia.paste(imagen)
    return _comprimir(limpia, VERSION_COMPLETA), _comprimir(limpia, VERSION_MINIATURA)


def _comprimir(imagen, version):
    """WebP que no pasa de su peso: primero baja la calidad y, si no basta, el tamaño."""
    from PIL import Image

    lado = version["lado_px"]
    calidad = version["calidad"]
    while True:
        reducida = imagen.copy()
        # `thumbnail` conserva la proporción y nunca amplía
        reducida.thumbnail((lado, lado), Image.Resampling.LANCZOS)
        salida = io.BytesIO()
        reducida.save(salida, "WEBP", quality=calidad, method=6)
        if salida.tell() <= version["peso_maximo_bytes"]:
            return salida.getvalue()
        if calidad > CALIDAD_MINIMA:
            calidad -= PASO_CALIDAD
        else:
            lado = int(max(reducida.size) * REDUCCION_DE_LADO)
