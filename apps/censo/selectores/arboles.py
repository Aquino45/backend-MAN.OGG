"""Lecturas de los árboles y los sectores: lo que alimenta el mapa y la cartilla de cada árbol.

La API pública solo ve los árboles vigentes y publicados (`publicados()`): lo que está en la
papelera o en revisión no sale.

Aquí no se sabe de HTTP ni se escribe en la BD. Las coordenadas se guardan en UTM y se
entregan en WGS 84 (`SRID_MAPA`), transformadas por PostGIS; el redondeo lo hace el serializer.
"""

from django.contrib.gis.db.models.functions import Transform
from django.db.models import Count, Q

from apps.censo.models import Arbol, AyudaCampo, Sector, ValorCatalogo
from apps.censo.selectores.capsulas import armar_capsulas, buscar_ficha
from apps.censo.selectores.textos import RELACIONES_DEL_ARBOL
from config.constantes.calidad import ESTADO_REGISTRO_PUBLICADO
from config.constantes.general import SRID_MAPA


def publicados():
    """Los árboles que salen en la web: vigentes y con el registro publicado.

    Es el único lugar donde se decide qué ve el público; las lecturas de la API parten de aquí.
    """
    return Arbol.objects.filter(estado_registro=ESTADO_REGISTRO_PUBLICADO)


def sectores_con_total():
    """Los sectores del campus por `id`, con su total de árboles y su polígono para el mapa.

    Cuenta solo los árboles publicados, en una sola consulta. Los de la papelera y los que están
    en revisión no cuentan: el conteo por la relación inversa no pasa por `publicados()`, así que
    el mismo criterio se repite aquí.
    """
    return Sector.objects.annotate(
        total_arboles=Count(
            "arboles",
            filter=Q(
                arboles__eliminado_en__isnull=True,
                arboles__estado_registro=ESTADO_REGISTRO_PUBLICADO,
            ),
        ),
        geom_mapa=Transform("geom", SRID_MAPA),
    ).order_by("id")


def arboles_de_sector(sector_id):
    """Los árboles de un sector por `codigo`, con su posición lista para el mapa.

    Devuelve `None` si el sector no existe. Solo salen los publicados.
    """
    if not Sector.objects.filter(id=sector_id).exists():
        return None
    arboles = publicados().filter(sector_id=sector_id).select_related(*RELACIONES_DEL_ARBOL)
    return arboles.annotate(**_con_ubicacion_mapa()).order_by("codigo")


def arbol_por_codigo(codigo):
    """La cartilla de un árbol, o `None` si no existe o está en revisión.

    Trae la posición lista para el mapa (`ubicacion_mapa`, en WGS 84) y también la ubicación UTM
    tal como está guardada (`ubicacion`), de donde salen las coordenadas UTM de la cartilla.
    Deja también armadas sus `capsulas` y su `ficha_especie` (null si su especie no tiene la ficha
    publicada), con 2 consultas más: las ayudas activas y los valores activos del catálogo. La
    especie, el grupo y los estados vienen en la misma consulta del árbol.
    """
    arbol = (
        publicados()
        .select_related(*RELACIONES_DEL_ARBOL)
        .annotate(**_con_ubicacion_mapa())
        .filter(codigo=codigo)
        .first()
    )
    if arbol is None:
        return None
    ayudas = list(AyudaCampo.objects.filter(activo=True))
    valores = list(ValorCatalogo.objects.filter(activo=True))
    arbol.capsulas = armar_capsulas(arbol, ayudas, valores)
    arbol.ficha_especie = buscar_ficha(arbol)
    return arbol


def _con_ubicacion_mapa():
    """Anotación común: la ubicación del árbol transformada a WGS 84."""
    return {"ubicacion_mapa": Transform("ubicacion", SRID_MAPA)}
