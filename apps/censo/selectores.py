"""Lecturas del censo: las consultas que alimentan el mapa y la cartilla de cada árbol.

Los de la API pública solo ven los árboles vigentes y publicados (`publicados()`): lo que está en
la papelera o en revisión no sale. Los del panel (conteos del catálogo) ven todos los vigentes.

Aquí no se sabe de HTTP ni se escribe en la BD. Las coordenadas se guardan en UTM y se
entregan en WGS 84 (`SRID_MAPA`), transformadas por PostGIS; el redondeo lo hace el serializer.
"""

from pathlib import Path

from django.conf import settings
from django.contrib.gis.db.models.functions import Transform
from django.db.models import Count, F, Q, TextField
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Coalesce

from apps.censo.models import Arbol, AyudaCampo, Sector, ValorCatalogo
from apps.censo.servicios.capsulas import armar_capsulas, buscar_ficha
from apps.censo.servicios.resolver_campos import RELACIONES_DEL_ARBOL
from config.constantes.calidad import ESTADO_REGISTRO_PUBLICADO
from config.constantes.catalogos import CAMPO_ORIGEN, CAMPOS_CATALOGADOS, CAMPOS_ESTADO_ARBOL
from config.constantes.fotos import CARPETA_FOTOS, EXTENSION_FOTO, SUFIJO_MINIATURA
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


def conteo_de_valores_de_arboles():
    """Cuántos árboles vigentes tienen cada valor, como `{(campo, valor): total}`.

    Mira los campos catalogados. Un valor del catálogo se cuenta por su texto; lo que la planilla
    trajo y no se pudo resolver se cuenta tal cual (`valores_originales`: «bueno» y «Bueno» van
    aparte). Se omiten los vacíos.
    """
    conteo = {}
    for campo in CAMPOS_ESTADO_ARBOL:
        filas = Arbol.objects.filter(**{f"{campo}__isnull": False}).values(f"{campo}__valor")
        for fila in filas.annotate(total=Count("pk")):
            conteo[(campo, fila[f"{campo}__valor"])] = fila["total"]
    filas = Arbol.objects.filter(especie__origen__isnull=False).values("especie__origen__valor")
    for fila in filas.annotate(total=Count("pk")):
        conteo[(CAMPO_ORIGEN, fila["especie__origen__valor"])] = fila["total"]
    for campo, texto in _textos_sin_resolver():
        conteo[(campo, texto)] = conteo.get((campo, texto), 0) + 1
    return conteo


def _textos_sin_resolver():
    """`(campo, texto)` de cada texto catalogado que un árbol vigente trae y no tiene resuelto."""
    resueltos = {campo: f"{campo}_id" for campo in CAMPOS_ESTADO_ARBOL}
    resueltos[CAMPO_ORIGEN] = "especie__origen_id"
    arboles = Arbol.objects.exclude(valores_originales={}).values(
        "valores_originales", *resueltos.values()
    )
    for arbol in arboles:
        for campo in CAMPOS_CATALOGADOS:
            texto = arbol["valores_originales"].get(campo)
            if isinstance(texto, str) and texto.strip() and arbol[resueltos[campo]] is None:
                yield campo, texto


def valores_fuera_del_catalogo():
    """Los valores de los árboles vigentes que no están en el catálogo, por campo y valor.

    La comparación es exacta, para que se vean las variantes de escritura. Un valor inactivo
    del catálogo cuenta como parte del catálogo. Cada elemento: `campo`, `valor`, `total_arboles`.
    """
    catalogados = set(ValorCatalogo.objects.values_list("campo", "valor"))
    return [
        {"campo": campo, "valor": valor, "total_arboles": total}
        for (campo, valor), total in sorted(conteo_de_valores_de_arboles().items())
        if (campo, valor) not in catalogados
    ]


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
