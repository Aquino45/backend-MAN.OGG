"""Cápsulas de ayuda de la cartilla, armadas por árbol.

Armar es puro: recibe el árbol y el contenido ya leído, y no consulta la BD. La carga inicial del
contenido vive en `apps.censo.servicios.capsulas`.
"""

from apps.censo.selectores.textos import texto_de
from apps.core.normalizacion import lineas_de, normalizar
from config.constantes.catalogos import CAMPOS_CATALOGADOS


def armar_capsulas(arbol, ayudas, valores):
    """Una cápsula por cada ayuda activa, en su orden (y después por campo).

    `en_este_arbol` es la explicación del valor activo del catálogo que coincide, normalizado,
    con el valor que tiene el árbol en ese campo; `None` si el campo no es del árbol, está
    vacío o su valor no está en el catálogo.
    """
    explicaciones = {
        (valor.campo, normalizar(valor.valor)): valor.explicacion
        for valor in valores
        if valor.activo
    }
    activas = sorted((a for a in ayudas if a.activo), key=lambda a: (a.orden, a.campo))
    return [
        {
            "campo": ayuda.campo,
            "titulo": ayuda.titulo,
            "que_es": ayuda.que_es,
            "en_este_arbol": _explicacion_del_valor(arbol, ayuda.campo, explicaciones),
        }
        for ayuda in activas
    ]


def _explicacion_del_valor(arbol, campo, explicaciones):
    if campo not in CAMPOS_CATALOGADOS:
        return None
    valor = texto_de(arbol, campo)
    return explicaciones.get((campo, normalizar(valor))) if isinstance(valor, str) else None


def buscar_ficha(arbol):
    """La ficha de la especie del árbol, con la forma del contrato, o `None`.

    Sale de la especie del árbol y solo si su ficha está publicada.
    """
    especie = arbol.especie
    if especie is None or not especie.ficha_publicada:
        return None
    return {
        "nombre_cientifico": especie.nombre_cientifico,
        "nombre_comun": especie.nombre_comun,
        "beneficios": lineas_de(especie.beneficios),
        "dato_curioso": especie.dato_curioso,
        "historia": especie.historia,
        "datos_curiosos": lineas_de(especie.datos_curiosos),
        "cuidados": especie.cuidados,
        "fuente": especie.fuente_ficha,
    }
