"""Controladores del censo. Delgados: validan la ruta, piden al selector y devuelven el DTO."""

import re
from pathlib import Path

from django.conf import settings
from django.http import Http404
from django.views.static import serve
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.censo.api.serializers import (
    ArbolResumenColeccionSerializer,
    ArbolSerializer,
    SectorColeccionSerializer,
)
from apps.censo.selectores import (
    arbol_por_codigo,
    arboles_de_sector,
    conteos_por_sector_y_especie,
    es_foto_publicada,
    fotos_de_arboles,
    sectores_con_total,
)
from config.constantes.fotos import CARPETA_FOTOS
from config.constantes.general import PATRON_CODIGO_ARBOL


def _contexto_con_fotos(request):
    return {"request": request, "fotos": fotos_de_arboles()}


def foto_de_arbol(request, nombre):
    """Un archivo de foto de un árbol publicado; si el árbol no está publicado, da 404."""
    if not es_foto_publicada(nombre):
        raise Http404
    return serve(request, nombre, document_root=Path(settings.MEDIA_ROOT) / CARPETA_FOTOS)


@api_view(["GET"])
def sectores(request):
    """Los sectores del campus como GeoJSON, con su total de árboles."""
    return Response(SectorColeccionSerializer(sectores_con_total()).data)


@api_view(["GET"])
def arboles_de_un_sector(request, sector_id):
    """Los árboles de un sector como GeoJSON; un sector que no existe es un 404."""
    arboles = arboles_de_sector(sector_id)
    if arboles is None:
        raise NotFound()
    contexto = _contexto_con_fotos(request)
    return Response(ArbolResumenColeccionSerializer(arboles, context=contexto).data)


@api_view(["GET"])
def conteos(request):
    """Cuántos árboles hay por sector y especie: vivos, sin ubicar, muertos y en revisión."""
    return Response({"filas": conteos_por_sector_y_especie()})


@api_view(["GET"])
def arbol(request, codigo):
    """La cartilla de un árbol. Un código mal formado ni se busca: da 404 como uno ausente."""
    if not re.fullmatch(PATRON_CODIGO_ARBOL, codigo):
        raise NotFound()
    arbol_encontrado = arbol_por_codigo(codigo)
    if arbol_encontrado is None:
        raise NotFound()
    return Response(ArbolSerializer(arbol_encontrado, context=_contexto_con_fotos(request)).data)
