"""Lecturas de los árboles y los sectores: lo que alimenta el mapa y la cartilla de cada árbol.

La API pública solo ve los árboles vigentes y publicados (`publicados()`): lo que está en la
papelera o en revisión no sale.

Aquí no se sabe de HTTP ni se escribe en la BD. Las coordenadas se guardan en UTM y se
entregan en WGS 84 (`SRID_MAPA`), transformadas por PostGIS; el redondeo lo hace el serializer.
"""

from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.contrib.gis.db.models.functions import Transform
from django.db.models import Count, F, Q, TextField
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Coalesce

from apps.censo.models import Arbol, AyudaCampo, Sector, ValorCatalogo
from apps.censo.selectores.capsulas import armar_capsulas, buscar_ficha
from apps.censo.selectores.textos import RELACIONES_DEL_ARBOL
from config.constantes.calidad import ESTADO_REGISTRO_PUBLICADO
from config.constantes.fotos import CARPETA_FOTOS, EXTENSION_FOTO, SUFIJO_MINIATURA
from config.constantes.general import SRID_MAPA


def publicados():
    """Los árboles que salen en la web: vigentes, con el registro publicado y vivos.

    Un muerto con datos válidos se publica, pero no sale en el mapa, ni en la lista, ni en el total
    del sector, ni tiene cartilla pública: solo se cuenta en `/conteos`. Es el único lugar donde
    se decide qué ve el público; las lecturas de la API parten de aquí.
    """
    return Arbol.objects.filter(estado_registro=ESTADO_REGISTRO_PUBLICADO, es_muerto=False)


def sectores_con_total():
    """Los sectores del campus por `id`, con su total de árboles y su polígono para el mapa.

    Cuenta solo los árboles publicados y vivos, en una sola consulta. Los de la papelera, los
    muertos y los que están en revisión no cuentan: el conteo por la relación inversa no pasa por
    `publicados()`, así que el mismo criterio se repite aquí.
    """
    return Sector.objects.annotate(
        total_arboles=Count(
            "arboles",
            filter=Q(
                arboles__eliminado_en__isnull=True,
                arboles__estado_registro=ESTADO_REGISTRO_PUBLICADO,
                arboles__es_muerto=False,
            ),
        ),
        geom_mapa=Transform("geom", SRID_MAPA),
    ).order_by("id")


def conteos_por_sector_y_especie():
    """Cuántos árboles hay por sector y por especie, desde la base y en una sola consulta.

    Cada árbol vigente cae en una sola categoría, en este orden: muerto; sin ubicar (vivo sin
    coordenadas); vivo publicado; en revisión (vivo con coordenadas, en revisión por otro motivo).
    `vivos` suma los publicados y los sin ubicar. La especie es la vinculada y, si no hay, el nombre
    que trajo la planilla.
    """
    vivo = Q(es_muerto=False)
    con_ubicacion = Q(ubicacion__isnull=False)
    filas = (
        Arbol.objects.annotate(
            cientifico=Coalesce(
                F("especie__nombre_cientifico"),
                KeyTextTransform("nombre_cientifico", "valores_originales"),
                output_field=TextField(),
            ),
            comun=Coalesce(
                F("especie__nombre_comun"),
                KeyTextTransform("nombre_comun", "valores_originales"),
                output_field=TextField(),
            ),
        )
        .values("sector_id", "cientifico", "comun")
        .annotate(
            vivos_publicados=Count(
                "pk",
                filter=vivo & con_ubicacion & Q(estado_registro=ESTADO_REGISTRO_PUBLICADO),
            ),
            sin_ubicar=Count("pk", filter=vivo & Q(ubicacion__isnull=True)),
            muertos=Count("pk", filter=Q(es_muerto=True)),
            en_revision=Count(
                "pk", filter=vivo & con_ubicacion & ~Q(estado_registro=ESTADO_REGISTRO_PUBLICADO)
            ),
        )
        .order_by("sector_id", "cientifico", "comun")
    )
    return [
        {
            "sector": fila["sector_id"],
            "nombre_cientifico": fila["cientifico"],
            "nombre_comun": fila["comun"],
            "vivos_publicados": fila["vivos_publicados"],
            "sin_ubicar": fila["sin_ubicar"],
            "vivos": fila["vivos_publicados"] + fila["sin_ubicar"],
            "muertos": fila["muertos"],
            "en_revision": fila["en_revision"],
        }
        for fila in filas
    ]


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


def fotos_de_arboles():
    """Las fotos publicadas, por `uid`: `{uid: {"foto": ruta, "miniatura": ruta}}`.

    Un árbol entra solo si tiene los dos archivos en los medios (los deja `importar_fotos`).
    """
    carpeta = Path(settings.MEDIA_ROOT) / CARPETA_FOTOS
    nombres = {ruta.name for ruta in carpeta.glob(f"*{EXTENSION_FOTO}")}
    base = f"{settings.MEDIA_URL}{CARPETA_FOTOS}/"
    fotos = {}
    for nombre in nombres:
        uid = nombre.removesuffix(EXTENSION_FOTO)
        miniatura = f"{uid}{SUFIJO_MINIATURA}{EXTENSION_FOTO}"
        if miniatura in nombres:
            fotos[uid] = {"foto": base + nombre, "miniatura": base + miniatura}
    return fotos


def es_foto_publicada(nombre):
    """True si `nombre` pertenece a la foto o miniatura de un árbol publicado."""
    if not nombre.endswith(EXTENSION_FOTO):
        return False
    uid = nombre.removesuffix(EXTENSION_FOTO).removesuffix(SUFIJO_MINIATURA)
    try:
        UUID(uid)
    except ValueError:
        return False
    return publicados().filter(uid=uid).exists()
