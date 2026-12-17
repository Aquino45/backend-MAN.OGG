"""Lectura para las placas: los árboles de un sector, publicados o no. Solo la usa un admin."""

from django.db.models import F, TextField
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Coalesce

from apps.censo.models import Arbol, Sector
from config.constantes.general import FORMATO_PREFIJO_CODIGO


def arboles_para_placas(sector_id, codigos=None):
    """Los árboles vivos y vigentes de un sector por `codigo`, estén publicados o no.

    Sin `codigos` salen los que llevan el prefijo del sector; con ellos, solo los que existan de
    esa lista. Devuelve `None` si el sector no existe.
    """
    if not Sector.objects.filter(id=sector_id).exists():
        return None
    if codigos is None:
        arboles = Arbol.objects.filter(
            codigo__startswith=FORMATO_PREFIJO_CODIGO.format(sector=sector_id)
        )
    else:
        arboles = Arbol.objects.filter(codigo__in=codigos)
    return (
        arboles.filter(es_muerto=False)
        .annotate(
            nombre_comun=Coalesce(
                F("especie__nombre_comun"),
                KeyTextTransform("nombre_comun", "valores_originales"),
                output_field=TextField(),
            )
        )
        .values("codigo", "nombre_comun", "estado_registro", "ubicacion")
        .order_by("codigo")
    )
