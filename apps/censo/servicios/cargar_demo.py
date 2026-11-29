"""Carga y borra los árboles simulados de los sectores 2 a 5 del Censo arbóreo UPeU Lima.

El archivo se valida entero antes de escribir nada (`validar_demo`); la carga se puede repetir
sin duplicar.
"""

from dataclasses import dataclass, field
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.censo.models import Arbol, Sector
from apps.censo.servicios.calidad_registro import CAMPOS_DEL_ESTADO, aplicar, cargar_catalogo
from apps.censo.servicios.importar_planilla import ArbolFueraDeSector
from apps.censo.servicios.resolver_campos import Resolutor, aplicar_textos
from apps.censo.servicios.validar_demo import leer_archivo, validar
from config.constantes.calidad import PATRON_CODIGO_DEMO
from config.constantes.catalogos import CAMPOS_TEXTO_RESUELTOS


@dataclass
class ReporteDemo:
    """Resultado de cargar los árboles simulados."""

    archivo: str = ""
    creados: int = 0
    actualizados: int = 0
    fuera_de_sector: list[ArbolFueraDeSector] = field(default_factory=list)
    destacados_por_sector: dict[int, int] = field(default_factory=dict)


def cargar_demo(ruta):
    """Valida el archivo entero y, si todo está bien, hace upsert por `codigo`.

    Lanza ValueError (con todos los problemas juntos) y no guarda nada si algo no sirve.
    """
    ruta = Path(ruta)
    crudos = leer_archivo(ruta)
    sectores = Sector.objects.in_bulk()
    registros = validar(crudos, set(sectores))
    existentes = Arbol.todos.filter(codigo__in=[r.codigo for r in registros]).in_bulk(
        field_name="codigo"
    )
    catalogo = cargar_catalogo()
    resolutor = Resolutor.desde_bd()
    guardados = {}
    reporte = ReporteDemo(archivo=ruta.name)
    with transaction.atomic():
        # Primero los no destacados: así el tope de Arbol.clean() no salta a mitad de una recarga.
        for registro in sorted(registros, key=lambda r: r.destacado):
            arbol = existentes.get(registro.codigo) or Arbol(codigo=registro.codigo)
            if arbol.pk is None:
                reporte.creados += 1
            else:
                reporte.actualizados += 1
            guardados[registro.codigo] = _guardar(arbol, registro, catalogo, resolutor)
        for registro in registros:
            aviso = _aviso_fuera_de_sector(guardados[registro.codigo], sectores[registro.id_sector])
            if aviso is not None:
                reporte.fuera_de_sector.append(aviso)
        reporte.destacados_por_sector = _contar_destacados({r.id_sector for r in registros})
    return reporte


def borrar_demo():
    """Borra en definitivo los árboles simulados (demo y con la letra demo) y cuenta los borrados.

    Incluye los que están en la papelera. Un árbol real nunca se toca: los simulados no son
    registros del censo.
    """
    _, borrados_por_modelo = Arbol.todos.filter(
        demo=True, codigo__regex=PATRON_CODIGO_DEMO
    ).delete()
    return borrados_por_modelo.get(Arbol._meta.label, 0)


def _guardar(arbol, registro, catalogo, resolutor):
    """Copia los valores, valida con el modelo, guarda y aplica la regla de calidad."""
    textos = {n: v for n, v in registro.valores.items() if n in CAMPOS_TEXTO_RESUELTOS}
    for nombre, valor in registro.valores.items():
        if nombre not in textos:
            setattr(arbol, nombre, valor)
    aplicar_textos(arbol, textos, resolutor)
    arbol.sector_id = registro.id_sector
    arbol.co2_simulado = True  # el CO₂ de un ejemplo siempre es simulado; sin CO₂ la regla lo quita
    # PostGIS transforma el punto de WGS84 al SRID del campo al guardar; Python no lo toca.
    arbol.ubicacion = registro.ubicacion
    try:
        arbol.full_clean()
    except ValidationError as error:
        raise ValueError(f"{registro.codigo}: {'; '.join(error.messages)}") from error
    arbol.save()
    arbol.refresh_from_db(fields=["ubicacion"])  # ya en UTM: la regla mide contra el sector
    aplicar(arbol, catalogo)
    arbol.save(update_fields=CAMPOS_DEL_ESTADO)
    return arbol


def _aviso_fuera_de_sector(arbol, sector):
    """Aviso si el punto ya transformado cae fuera del polígono de su sector."""
    if arbol.ubicacion is None or sector.geom.covers(arbol.ubicacion):
        return None
    return ArbolFueraDeSector(arbol.codigo, sector.id, sector.geom.distance(arbol.ubicacion))


def _contar_destacados(ids_sectores):
    """Destacados que quedaron en la BD en cada sector tocado por la carga."""
    cuenta = dict.fromkeys(sorted(ids_sectores), 0)
    for id_sector in Arbol.objects.filter(destacado=True, sector_id__in=ids_sectores).values_list(
        "sector_id", flat=True
    ):
        cuenta[id_sector] += 1
    return cuenta
