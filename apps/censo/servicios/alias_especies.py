"""Agrega variantes de escritura como alias y enlaza los árboles que las traían (BE-045).

Solo toca árboles sin especie cuyo nombre científico de la planilla es una de las variantes del
archivo, y solo les pone la especie: no cambia su estado ni sus motivos de revisión (la regla de
calidad no recuerda que un árbol quedó en revisión por duplicado y lo publicaría). Se puede
repetir.
"""

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from django.db import transaction

from apps.censo.models import Arbol, Especie
from apps.censo.servicios.normalizacion import lineas_de, normalizar
from apps.censo.servicios.resolver_campos import texto_de_especie
from apps.censo.servicios.validar_especie import validar_nombres_de_especie
from config.constantes.general import SEPARADOR_DE_LINEAS

CAMPOS_QUE_DA_LA_ESPECIE = ("nombre_cientifico", "nombre_comun", "origen")
MOTIVO_HISTORIAL = "Enlace a la especie por alias seguro"


@dataclass
class Reporte:
    alias_nuevos: list = field(default_factory=list)
    sin_especie_en_catalogo: list = field(default_factory=list)
    enlazados: Counter = field(default_factory=Counter)


@transaction.atomic
def aplicar_alias(ruta, *, escribir=True):
    """Aplica el archivo y devuelve el `Reporte`; con `escribir=False` todo se deshace al final."""
    reporte = Reporte()
    por_variante = {}
    for dato in json.loads(Path(ruta).read_text(encoding="utf-8"))["alias"]:
        especie = Especie.objects.filter(nombre_cientifico=dato["nombre_cientifico"]).first()
        if especie is None:
            reporte.sin_especie_en_catalogo.append(dato["nombre_cientifico"])
            continue
        _agregar_alias(especie, dato["variante"], reporte)
        por_variante[normalizar(dato["variante"])] = especie
    _enlazar(por_variante, reporte)
    if not escribir:
        transaction.set_rollback(True)
    return reporte


def _agregar_alias(especie, variante, reporte):
    actuales = lineas_de(especie.alias)
    if normalizar(variante) in {normalizar(texto) for texto in actuales}:
        return
    especie.alias = SEPARADOR_DE_LINEAS.join([*actuales, variante])
    validar_nombres_de_especie(especie.nombre_cientifico, especie.alias, especie.pk)
    especie.save(update_fields=["alias"])
    reporte.alias_nuevos.append((especie.nombre_cientifico, variante))


def _enlazar(por_variante, reporte):
    for arbol in Arbol.todos.filter(especie__isnull=True).order_by("codigo"):
        originales = dict(arbol.valores_originales or {})
        variante = originales.get("nombre_cientifico")
        especie = por_variante.get(normalizar(variante))
        if especie is None:
            continue
        for campo in CAMPOS_QUE_DA_LA_ESPECIE:
            if normalizar(originales.get(campo)) == normalizar(texto_de_especie(especie, campo)):
                originales.pop(campo, None)
        arbol.especie, arbol.valores_originales = especie, originales
        arbol._change_reason = MOTIVO_HISTORIAL
        arbol.save(update_fields=["especie", "valores_originales"])
        reporte.enlazados[variante] += 1
