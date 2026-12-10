"""Apoyo de las fronteras de un sector: árboles que quedarían fuera, recálculo y avisos.

Al cambiar el polígono de un sector se cuenta cuántos árboles quedarían fuera y, al guardarlo, se
vuelve a aplicar la regla de calidad (`calidad_registro`) a los árboles del sector.
"""

from dataclasses import dataclass

from django.db import transaction

from apps.censo.models import Arbol
from apps.censo.selectores.textos import RELACIONES_DEL_ARBOL
from apps.censo.servicios.calidad_registro import CAMPOS_DEL_ESTADO, aplicar, cargar_catalogo
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION, ESTADO_REGISTRO_PUBLICADO
from config.constantes.geometrias import (
    MENSAJE_SECTOR_A_REVISION_UNO,
    MENSAJE_SECTOR_A_REVISION_VARIOS,
    MENSAJE_VISTA_PREVIA_SECTOR_UNO,
    MENSAJE_VISTA_PREVIA_SECTOR_VARIOS,
    MOTIVO_HISTORIAL_FRONTERA_SECTOR,
    TOLERANCIA_FUERA_DE_SECTOR_M,
)


@dataclass
class ResultadoRecalculo:
    """Cuántos árboles de un sector cambiaron de estado al recalcular su calidad."""

    a_revision: int = 0
    publicados: int = 0


def contar_arboles_fuera(sector_id, poligono):
    """Cuántos árboles del sector quedarían a más de la tolerancia del polígono (en UTM)."""
    cerca = Arbol.objects.filter(sector_id=sector_id, ubicacion__isnull=False)
    return cerca.exclude(ubicacion__dwithin=(poligono, TOLERANCIA_FUERA_DE_SECTOR_M)).count()


def recalcular_calidad_del_sector(sector):
    """Aplica la regla de calidad a los árboles del sector y guarda solo los que cambian.

    Cada cambio queda en el historial del árbol. Devuelve cuántos pasaron a revisión y cuántos
    volvieron a publicarse.
    """
    catalogo = cargar_catalogo()
    resultado = ResultadoRecalculo()
    arboles = Arbol.objects.filter(sector=sector).select_related("sector", *RELACIONES_DEL_ARBOL)
    with transaction.atomic():
        for arbol in arboles:
            antes = {campo: getattr(arbol, campo) for campo in CAMPOS_DEL_ESTADO}
            aplicar(arbol, catalogo, sector.geom)
            if antes == {campo: getattr(arbol, campo) for campo in CAMPOS_DEL_ESTADO}:
                continue
            arbol._change_reason = MOTIVO_HISTORIAL_FRONTERA_SECTOR.format(sector_id=sector.id)
            arbol.save(update_fields=CAMPOS_DEL_ESTADO)
            if antes["estado_registro"] == arbol.estado_registro:
                continue
            if arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION:
                resultado.a_revision += 1
            elif arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO:
                resultado.publicados += 1
    return resultado


def mensaje_vista_previa(cuantos):
    """Qué pasaría con `cuantos` árboles si se guarda el polígono nuevo del sector."""
    plantilla = (
        MENSAJE_VISTA_PREVIA_SECTOR_UNO if cuantos == 1 else MENSAJE_VISTA_PREVIA_SECTOR_VARIOS
    )
    return plantilla.format(cuantos=cuantos, tolerancia_m=TOLERANCIA_FUERA_DE_SECTOR_M)


def mensaje_a_revision(cuantos):
    """El aviso de los árboles que pasaron a revisión al guardar la frontera del sector."""
    plantilla = MENSAJE_SECTOR_A_REVISION_UNO if cuantos == 1 else MENSAJE_SECTOR_A_REVISION_VARIOS
    return plantilla.format(cuantos=cuantos)
