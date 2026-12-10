"""Ayudas comunes de los casos de uso: rutas de `datos/`, la API pública y el panel."""

import json
from pathlib import Path

from django.contrib.gis.geos import Point
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.censo.models import Arbol, LoteCarga, Sector
from config.constantes.general import PREFIJO_API, SRID_UTM_CENSO
from tests.censo.conftest import (
    FUENTE_PANEL,
    MEDIDAS_FILA_COMPLETA,
    NOMBRE_ARCHIVO,
    TEXTOS_FILA_COMPLETA,
    VALORES_COMPLETOS,
    crear_planilla,
    fila,
)
from tests.censo.test_admin import formulario_completo

RAIZ_DATOS = Path(__file__).resolve().parents[2] / "datos"
RUTA_SECTORES = RAIZ_DATOS / "sectores" / "sectores-utm18s-v0.geojson"
RUTA_CAPSULAS = RAIZ_DATOS / "capsulas" / "capsulas-v0.json"
RUTA_DEMO = RAIZ_DATOS / "demo" / "arboles-demo-v0.json"
RUTA_COMPLETAR = RAIZ_DATOS / "demo" / "completar-ejemplo-v1.json"
SRID_DEL_WIDGET = 3857
# Los textos de una fila completa, con los valores que sí están en el catálogo de las cápsulas.
TEXTOS_CATALOGADOS = {
    campo: VALORES_COMPLETOS.get(campo, valor) for campo, valor in TEXTOS_FILA_COMPLETA.items()
}


def leer_json(ruta):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def fila_buena(punto, codigo, desplazamiento_m=0, **extra):
    """Una fila de planilla completa y consistente; cada código lleva su propio punto."""
    este, norte = punto
    datos = {**TEXTOS_CATALOGADOS, **MEDIDAS_FILA_COMPLETA}
    datos.update(utm_este_m=este + desplazamiento_m, utm_norte_m=norte, codigo=codigo)
    return fila(**{**datos, **extra})


def planilla_en(ruta_carpeta, filas):
    """Escribe la planilla sintética y devuelve sus bytes (el archivo que se sube)."""
    return crear_planilla(ruta_carpeta / NOMBRE_ARCHIVO, filas).read_bytes()


# --- la API pública --------------------------------------------------------------------------


def ruta_api(*partes):
    return f"/{PREFIJO_API}" + "/".join(str(parte) for parte in partes)


def sectores_publicos(cliente_api):
    respuesta = cliente_api.get(ruta_api("sectores"))
    assert respuesta.status_code == 200
    return respuesta.json()["features"]


def arboles_publicos_de(cliente_api, sector_id):
    respuesta = cliente_api.get(ruta_api("sectores", sector_id, "arboles"))
    assert respuesta.status_code == 200
    return respuesta.json()["features"]


def codigos_publicos(cliente_api):
    """Los códigos que ve el público, recorriendo la API sector por sector."""
    codigos = []
    for sector in sectores_publicos(cliente_api):
        codigos += [a["id"] for a in arboles_publicos_de(cliente_api, sector["id"])]
    return sorted(codigos)


def totales_por_sector(cliente_api):
    return {s["id"]: s["properties"]["total_arboles"] for s in sectores_publicos(cliente_api)}


def foto_publica(cliente_api):
    """Todo lo que ve el público: sectores y árboles por sector (para comparar antes y después)."""
    sectores = sectores_publicos(cliente_api)
    return {
        "sectores": sectores,
        "arboles": {s["id"]: arboles_publicos_de(cliente_api, s["id"]) for s in sectores},
    }


def cartilla(cliente_api, codigo):
    return cliente_api.get(ruta_api("arboles", codigo))


# --- el panel ---------------------------------------------------------------------------------


def mensajes(respuesta):
    return [str(mensaje) for mensaje in respuesta.context["messages"]]


def punto_utm(este, norte):
    return Point(este, norte, srid=SRID_UTM_CENSO)


def en_el_widget(punto):
    """La ubicación como la manda el mapa del panel: GeoJSON en el SRID del widget."""
    return punto.transform(SRID_DEL_WIDGET, clone=True).json


def subir_planilla(cliente, contenido):
    archivo = SimpleUploadedFile(NOMBRE_ARCHIVO, contenido)
    return cliente.post(reverse("admin:censo_lotecarga_changelist"), {"planilla": archivo})


def cargar_lote(cliente, contenido):
    """Sube la planilla por el panel y devuelve el lote validado que quedó."""
    respuesta = subir_planilla(cliente, contenido)
    assert respuesta.status_code == 302, respuesta.content.decode()
    return LoteCarga.objects.latest("id")


def ruta_lote(nombre, lote):
    return reverse(f"admin:censo_lotecarga_{nombre}", args=[lote.pk])


def punto_en_sector(sector_id, desplazamiento_m=0):
    """Un punto dentro del sector, corrido hacia el este (cada árbol lleva el suyo)."""
    punto = Sector.objects.get(id=sector_id).geom.point_on_surface
    return punto_utm(punto.x + desplazamiento_m, punto.y)


def formulario_de_arbol(codigo, sector_id=1, ubicacion=None, **extra):
    """Lo que manda el formulario del panel para un árbol completo; sin `ubicacion`, queda sin ella.

    Es de ejemplo (`demo`, que solo cambia el Administrador): así no pide brigada.
    """
    datos = {
        "codigo": codigo,
        "sector": sector_id,
        "fuente": FUENTE_PANEL,
        "demo": "on",
        "co2_simulado": "on",
    }
    datos.update(formulario_completo())
    if ubicacion is not None:
        datos.update(utm_este_m=f"{ubicacion.x:.2f}", utm_norte_m=f"{ubicacion.y:.2f}")
    datos.update(extra)
    return datos


def alta_en_el_panel(cliente, codigo, sector_id=1, desplazamiento_m=0, **extra):
    """Da de alta un árbol completo por el formulario del panel y devuelve la respuesta."""
    ubicacion = punto_en_sector(sector_id, desplazamiento_m)
    datos = formulario_de_arbol(codigo, sector_id, ubicacion, **extra)
    return cliente.post(reverse("admin:censo_arbol_add"), datos, follow=True)


def ruta_de_cambio(codigo):
    return reverse("admin:censo_arbol_change", args=[Arbol.todos.get(codigo=codigo).pk])
