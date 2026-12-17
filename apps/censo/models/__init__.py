"""Modelos del censo, un módulo por dominio: sector, árbol, catálogo (cápsulas), especies,
brigadas, cargas y placas. Se reexportan aquí para importarlos como
`from apps.censo.models import X`.

Los nombres de campo son los del contrato."""

from apps.censo.models.arbol import Arbol, ArbolEnPapelera, ArbolesEnPapelera, ArbolesVigentes
from apps.censo.models.brigadas import Brigada, GrupoBrigada
from apps.censo.models.carga import FilaCarga, LoteCarga, LoteCargas
from apps.censo.models.catalogo import AyudaCampo, ValorCatalogo
from apps.censo.models.especies import Especie
from apps.censo.models.placas import PlacasQR
from apps.censo.models.sector import Sector

__all__ = [
    "Arbol",
    "ArbolEnPapelera",
    "ArbolesEnPapelera",
    "ArbolesVigentes",
    "AyudaCampo",
    "Brigada",
    "Especie",
    "FilaCarga",
    "GrupoBrigada",
    "LoteCarga",
    "LoteCargas",
    "PlacasQR",
    "Sector",
    "ValorCatalogo",
]
