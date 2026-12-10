"""Geometrías del campus: conversión UTM y grados, caja del campus y sector de un punto.

Todo se guarda en UTM 18S (`SRID_UTM_CENSO`); el mapa dibuja en grados. La conversión de un punto
la hace PostGIS (`ST_Transform`). El apoyo del mapa del panel está en `mapa_del_panel` y el de
las fronteras de un sector, en `fronteras_del_sector`.
"""

from decimal import Decimal, InvalidOperation

from django.contrib.gis.db.models import Extent
from django.contrib.gis.geos import Point
from django.db import connection

from apps.censo.models import Sector
from config.constantes.general import (
    DECIMALES_COORDENADAS,
    DECIMALES_UTM,
    SRID_MAPA,
    SRID_UTM_CENSO,
)
from config.constantes.geometrias import (
    MARGEN_CAMPUS_M,
)

# --- conversión de coordenadas ----------------------------------------------------------------


def _transformar(x, y, srid_origen, srid_destino):
    """`(x, y)` de un punto en otro sistema de coordenadas, calculado por PostGIS."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ST_X(punto), ST_Y(punto) FROM "
            "(SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), %s), %s) AS punto) AS c",
            [float(x), float(y), srid_origen, srid_destino],
        )
        return cursor.fetchone()


def utm_a_grados(este_m, norte_m):
    """`(latitud, longitud)` en grados WGS 84 de un punto UTM 18S."""
    longitud, latitud = _transformar(este_m, norte_m, SRID_UTM_CENSO, SRID_MAPA)
    return latitud, longitud


def grados_a_utm(latitud, longitud):
    """`(este_m, norte_m)` en UTM 18S de un punto en grados WGS 84."""
    return _transformar(longitud, latitud, SRID_MAPA, SRID_UTM_CENSO)


# --- el campus -----------------------------------------------------------------------------------


def caja_del_campus():
    """`(este_min, norte_min, este_max, norte_max)` en UTM: los sectores más el margen; o None."""
    caja = Sector.objects.aggregate(caja=Extent("geom"))["caja"]
    if caja is None:
        return None
    este_min, norte_min, este_max, norte_max = caja
    return (
        este_min - MARGEN_CAMPUS_M,
        norte_min - MARGEN_CAMPUS_M,
        este_max + MARGEN_CAMPUS_M,
        norte_max + MARGEN_CAMPUS_M,
    )


def _en_utm(punto):
    return punto if punto.srid == SRID_UTM_CENSO else punto.transform(SRID_UTM_CENSO, clone=True)


def esta_en_el_campus(punto):
    """True si el punto cae dentro de la caja de los sectores con su margen."""
    caja = caja_del_campus()
    if caja is None:
        return False
    punto = _en_utm(punto)
    return caja[0] <= punto.x <= caja[2] and caja[1] <= punto.y <= caja[3]


def sector_que_contiene(punto):
    """El sector cuyo polígono contiene el punto (el de menor número si hay varios), o None."""
    return Sector.objects.filter(geom__covers=_en_utm(punto)).order_by("id").first()


def describir_punto(este_m, norte_m):
    """Lo que el panel muestra de un punto UTM: sus grados, si está en el campus y su sector."""
    punto = Point(float(este_m), float(norte_m), srid=SRID_UTM_CENSO)
    latitud, longitud = utm_a_grados(este_m, norte_m)
    sector = sector_que_contiene(punto)
    return {
        "utm_este_m": round(punto.x, DECIMALES_UTM),
        "utm_norte_m": round(punto.y, DECIMALES_UTM),
        "latitud": round(latitud, DECIMALES_COORDENADAS),
        "longitud": round(longitud, DECIMALES_COORDENADAS),
        "dentro_del_campus": esta_en_el_campus(punto),
        "sector_id": sector.id if sector else None,
    }


def leer_numero(texto):
    """El texto como número (con coma o punto decimal), o None si falta o no es un número."""
    try:
        numero = Decimal((texto or "").strip().replace(",", "."))
    except InvalidOperation:
        return None
    return float(numero) if numero.is_finite() else None


def en_rango(numero, rango, excluye_maximo=False):
    """True si el número existe y cae en `(mínimo, máximo)`."""
    if numero is None:
        return False
    minimo, maximo = rango
    return minimo <= numero < maximo if excluye_maximo else minimo <= numero <= maximo
