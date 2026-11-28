"""Los textos de un árbol ya cargado: lo que dicen sus tablas y, si falta, lo que trajo la planilla.

`texto_de` es la lectura que usan la regla de calidad, las cápsulas y la API. Una sola
implementación para todos. El camino contrario, del texto de la planilla a las tablas, vive en
`apps.censo.servicios.resolver_campos`.
"""

from apps.core.normalizacion import esta_vacio
from config.constantes.catalogos import (
    CAMPO_BRIGADA,
    CAMPO_GRUPO,
    CAMPO_ORIGEN,
    CAMPOS_DE_ESPECIE,
    CAMPOS_ESTADO_ARBOL,
    CAMPOS_TEXTO_RESUELTOS,
)

RELACIONES_DEL_ARBOL = ("especie__origen", "grupo__brigada", *CAMPOS_ESTADO_ARBOL)
"""Lo que se trae junto con el árbol (`select_related`) para leer sus textos sin más consultas."""


def texto_de_especie(especie, campo):
    """El texto de un dato que viene de la especie (nombre o origen), o None."""
    if especie is None:
        return None
    if campo == CAMPO_ORIGEN:
        return None if especie.origen is None else especie.origen.valor
    return getattr(especie, campo)


def texto_de(arbol, campo):
    """El texto de un dato del árbol: lo que dicen sus tablas y, si falta, lo que trajo la planilla.

    Nombres y origen salen de la especie; los estados, de su valor del catálogo; la brigada y el
    grupo, del grupo. Para cualquier otro campo devuelve el atributo del árbol.
    """
    if campo not in (*CAMPOS_TEXTO_RESUELTOS, CAMPO_GRUPO):
        return getattr(arbol, campo)
    valor = _de_las_tablas(arbol, campo)
    if esta_vacio(valor):
        return (arbol.valores_originales or {}).get(campo)
    return valor


def _de_las_tablas(arbol, campo):
    if campo in CAMPOS_DE_ESPECIE:
        return texto_de_especie(arbol.especie, campo)
    if campo == CAMPO_BRIGADA:
        return None if arbol.grupo is None else arbol.grupo.brigada.nombre
    if campo == CAMPO_GRUPO:
        return None if arbol.grupo is None else arbol.grupo.nombre
    catalogado = getattr(arbol, campo)
    return None if catalogado is None else catalogado.valor
