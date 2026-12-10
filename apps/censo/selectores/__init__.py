"""Lecturas del censo: las consultas que alimentan el mapa, la cartilla y el panel.

Cada módulo es una responsabilidad: `arboles` (lo que ve la API pública), `catalogo` (conteos del
panel), `textos` (el texto de un dato del árbol), `fotos` (las fotos
publicadas) y `capsulas` (el armado de las ayudas y la ficha).
Aquí no se sabe de HTTP ni se escribe en la BD, y nada se importa de `servicios`. Los nombres
públicos se reexportan para importarlos como `from apps.censo.selectores import arbol_por_codigo`.
"""

from apps.censo.selectores.arboles import (
    arbol_por_codigo,
    arboles_de_sector,
    conteos_por_sector_y_especie,
    publicados,
    sectores_con_total,
)
from apps.censo.selectores.capsulas import armar_capsulas, buscar_ficha
from apps.censo.selectores.catalogo import conteo_de_valores_de_arboles, valores_fuera_del_catalogo
from apps.censo.selectores.fotos import fotos_de_arboles
from apps.censo.selectores.textos import RELACIONES_DEL_ARBOL, texto_de, texto_de_especie

__all__ = [
    "RELACIONES_DEL_ARBOL",
    "arbol_por_codigo",
    "arboles_de_sector",
    "armar_capsulas",
    "buscar_ficha",
    "conteo_de_valores_de_arboles",
    "conteos_por_sector_y_especie",
    "fotos_de_arboles",
    "publicados",
    "sectores_con_total",
    "texto_de",
    "texto_de_especie",
    "valores_fuera_del_catalogo",
]
