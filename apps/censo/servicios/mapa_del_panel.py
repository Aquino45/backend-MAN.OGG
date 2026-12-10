"""Apoyo del mapa del panel: contexto de fondo, capas, lectura de coordenadas y avisos.

El contexto sale ya en grados (WGS 84) para dibujarlo tal cual. Lo que depende de dónde cae un
punto (sector, campus, conversión) viene de `geometrias`.
"""

import json
from urllib.parse import quote

from django.contrib.gis.db.models.functions import Transform

from apps.censo.models import Arbol, Sector
from apps.censo.servicios.geometrias import (
    describir_punto,
    en_rango,
    grados_a_utm,
    leer_numero,
    sector_que_contiene,
)
from config.constantes.general import SRID_MAPA
from config.constantes.geometrias import (
    MARGEN_CAMPUS_M,
    MENSAJE_COORDENADAS_ILEGIBLES,
    MENSAJE_FUERA_DEL_CAMPUS,
    MENSAJE_PUNTO_EN_OTRO_SECTOR,
    MENSAJE_PUNTO_EN_SECTOR,
    MENSAJE_PUNTO_SIN_SECTOR,
    RANGO_LATITUD_VALIDA_GRADOS,
    RANGO_LONGITUD_VALIDA_GRADOS,
    RANGO_UTM_ESTE_M,
    RANGO_UTM_NORTE_M,
)
from config.constantes.mapa import (
    ATRIBUCION_ESRI,
    ATRIBUCION_ESRI_URL,
    ATRIBUCION_OSM,
    ATRIBUCION_OSM_URL,
    CAMPO_LATITUD_ADMIN,
    CAMPO_LONGITUD_ADMIN,
    CAMPO_UTM_ESTE_ADMIN,
    CAMPO_UTM_NORTE_ADMIN,
    ESRI_URL_MOSAICOS,
    ID_CAPA_CALLES,
    ID_CAPA_SATELITE,
    NOMBRE_CAPA_CALLES,
    NOMBRE_CAPA_SATELITE,
    OSM_URL_MOSAICOS,
    TIPO_CONTEXTO_ARBOL,
    TIPO_CONTEXTO_SECTOR,
)


def contexto_del_mapa(sector_id=None, arbol_id=None):
    """Los sectores y los árboles como GeoJSON en grados, para verlos de fondo sin editarlos.

    Con `sector_id` (se edita ese sector) trae sus vecinos y solo sus árboles; con `arbol_id` (se
    edita ese árbol) trae los cinco sectores y los demás árboles. Los árboles de la papelera y los
    que no tienen ubicación no salen.
    """
    sectores = Sector.objects.annotate(geom_mapa=Transform("geom", SRID_MAPA))
    arboles = Arbol.objects.filter(ubicacion__isnull=False)
    if sector_id is not None:
        sectores = sectores.exclude(pk=sector_id)
        arboles = arboles.filter(sector_id=sector_id)
    if arbol_id is not None:
        arboles = arboles.exclude(pk=arbol_id)
    elementos = [
        _elemento(
            sector.geom_mapa,
            {"tipo": TIPO_CONTEXTO_SECTOR, "id": sector.id, "nombre": sector.nombre},
        )
        for sector in sectores
    ]
    arboles = arboles.annotate(punto_mapa=Transform("ubicacion", SRID_MAPA))
    elementos += [
        _elemento(arbol.punto_mapa, {"tipo": TIPO_CONTEXTO_ARBOL, "codigo": arbol.codigo})
        for arbol in arboles.only("codigo")
    ]
    return {"type": "FeatureCollection", "features": elementos}


def _elemento(geometria, propiedades):
    return {"type": "Feature", "geometry": json.loads(geometria.json), "properties": propiedades}


def capas_de_fondo(clave_esri):
    """Las capas de fondo del mapa: el satélite de Esri si hay clave, y siempre las calles."""
    calles = {
        "id": ID_CAPA_CALLES,
        "nombre": NOMBRE_CAPA_CALLES,
        "url": OSM_URL_MOSAICOS,
        "atribucion": ATRIBUCION_OSM,
        "atribucion_url": ATRIBUCION_OSM_URL,
    }
    if not clave_esri:
        return [calles]
    satelite = {
        "id": ID_CAPA_SATELITE,
        "nombre": NOMBRE_CAPA_SATELITE,
        "url": ESRI_URL_MOSAICOS.replace("{clave}", quote(clave_esri, safe="")),
        "atribucion": ATRIBUCION_ESRI,
        "atribucion_url": ATRIBUCION_ESRI_URL,
    }
    return [satelite, calles]


def convertir_parametros(parametros):
    """Respuesta del endpoint de coordenadas: el punto descrito, o `{"mensaje"}` si no se lee.

    `parametros` trae el UTM (este y norte) o los grados (latitud y longitud) como texto.
    """
    este = leer_numero(parametros.get(CAMPO_UTM_ESTE_ADMIN))
    norte = leer_numero(parametros.get(CAMPO_UTM_NORTE_ADMIN))
    latitud = leer_numero(parametros.get(CAMPO_LATITUD_ADMIN))
    longitud = leer_numero(parametros.get(CAMPO_LONGITUD_ADMIN))
    if en_rango(latitud, RANGO_LATITUD_VALIDA_GRADOS) and en_rango(
        longitud, RANGO_LONGITUD_VALIDA_GRADOS
    ):
        este, norte = grados_a_utm(latitud, longitud)
    if not (en_rango(este, RANGO_UTM_ESTE_M, True) and en_rango(norte, RANGO_UTM_NORTE_M, True)):
        return {"mensaje": MENSAJE_COORDENADAS_ILEGIBLES}
    descripcion = describir_punto(este, norte)
    fuera = MENSAJE_FUERA_DEL_CAMPUS.format(margen_m=MARGEN_CAMPUS_M)
    return {**descripcion, "mensaje": "" if descripcion["dentro_del_campus"] else fuera}


def mensaje_de_sector(arbol):
    """`(texto, es_aviso)`: en qué sector cae la ubicación del árbol y si hay algo que revisar."""
    sector = sector_que_contiene(arbol.ubicacion)
    datos = {"codigo": arbol.codigo, "sector_id": arbol.sector_id}
    if sector is None:
        return MENSAJE_PUNTO_SIN_SECTOR.format(**datos), True
    if sector.id != arbol.sector_id:
        return MENSAJE_PUNTO_EN_OTRO_SECTOR.format(cae_en=sector.id, **datos), True
    return MENSAJE_PUNTO_EN_SECTOR.format(nombre=sector.nombre, **datos), False


def fecha_de_la_marca(marca, ahora):
    """La fecha de la marca de ubicación editada: ninguna sin marca; con marca, `ahora`."""
    return ahora if marca else None
