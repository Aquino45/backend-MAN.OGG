"""Lectura y validación del archivo .json de historias de especies.

Valida el archivo entero y junta todos los problemas en un solo ValueError; no toca la BD.
El formato está en `datos/README.md`.
"""

import json
import re
from pathlib import Path

from apps.censo.servicios.normalizacion import normalizar
from config.constantes.catalogos import CONFIANZA_BAJA, CONFIANZAS_FICHA

CLAVES_FICHA = frozenset(
    {
        "nombre_cientifico",
        "nombre_comun",
        "historia",
        "datos_curiosos",
        "fuentes",
        "confianza",
        "provisional",
        "publicada",
        "notas_revision",
    }
)
"""Las claves obligatorias de cada ficha del archivo."""

CLAVES_OPCIONALES_FICHA = frozenset({"alias", "esperar_planilla"})
"""`alias`: otros nombres de la especie. `esperar_planilla`: la ficha se crea cuando llegan los
árboles, con el nombre científico exacto que escribe la planilla (el del archivo es de guía)."""

CLAVES_SINONIMO = frozenset({"de", "alias", "nota"})
"""Un sinónimo suma nombres alternativos a una especie que ya existe (sin ficha propia)."""

NUMERACION = re.compile(r"^\s*\(\d+\)")
"""«(1)» al empezar un dato: la numeración del documento no va en el texto publicado."""


def leer_archivo(ruta):
    """`(fichas, sinónimos)` del archivo ya validados. Lanza ValueError con todos los problemas."""
    contenido = _leer(Path(ruta))
    errores = []
    fichas = _validar_fichas(contenido["fichas"], errores)
    sinonimos = _validar_sinonimos(contenido.get("sinonimos", []), errores)
    if errores:
        raise ValueError("El archivo de historias no sirve:\n" + "\n".join(errores))
    return fichas, sinonimos


def _leer(ruta):
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"No se pudo leer {ruta}: {error}") from error
    if not isinstance(contenido, dict) or not isinstance(contenido.get("fichas"), list):
        raise ValueError(f"No se pudo leer {ruta}: se esperaba un objeto con la lista «fichas».")
    return contenido


def _validar_fichas(crudas, errores):
    vistos, fichas = set(), []
    for posicion, cruda in enumerate(crudas, start=1):
        nombre = f"fichas[{posicion}]"
        antes = len(errores)
        if _tiene_las_claves(cruda, CLAVES_FICHA, CLAVES_OPCIONALES_FICHA, nombre, errores):
            _validar_textos(cruda, nombre, errores)
            _validar_marcas(cruda, nombre, errores)
            clave = normalizar(cruda.get("nombre_cientifico"))
            if clave in vistos:
                errores.append(f"{nombre}: el nombre científico está repetido en el archivo.")
            vistos.add(clave)
        if len(errores) == antes:
            fichas.append({"alias": [], "esperar_planilla": False, **cruda})
    return fichas


def _validar_sinonimos(crudos, errores):
    if not isinstance(crudos, list):
        errores.append("sinonimos: se esperaba una lista.")
        return []
    sinonimos = []
    for posicion, cruda in enumerate(crudos, start=1):
        nombre = f"sinonimos[{posicion}]"
        antes = len(errores)
        if _tiene_las_claves(cruda, CLAVES_SINONIMO, frozenset(), nombre, errores):
            for clave in ("de", "nota"):
                if not _es_texto(cruda[clave]):
                    errores.append(f"{nombre}: «{clave}» debe ser un texto con contenido.")
            if not _lista_de_textos(cruda["alias"]) or not cruda["alias"]:
                errores.append(f"{nombre}: «alias» debe ser una lista con al menos un texto.")
        if len(errores) == antes:
            sinonimos.append(cruda)
    return sinonimos


def _tiene_las_claves(cruda, obligatorias, opcionales, nombre, errores):
    if not isinstance(cruda, dict):
        errores.append(f"{nombre}: se esperaba un objeto.")
        return False
    faltan, sobran = obligatorias - cruda.keys(), cruda.keys() - obligatorias - opcionales
    if faltan:
        errores.append(f"{nombre}: faltan las claves {', '.join(sorted(faltan))}.")
    if sobran:
        errores.append(f"{nombre}: claves desconocidas {', '.join(sorted(sobran))}.")
    return not (faltan or sobran)


def _es_texto(valor):
    return isinstance(valor, str) and bool(valor.strip())


def _lista_de_textos(valor):
    return isinstance(valor, list) and all(_es_texto(item) for item in valor)


def _validar_textos(cruda, nombre, errores):
    for clave in ("nombre_cientifico", "nombre_comun"):
        if not _es_texto(cruda[clave]):
            errores.append(f"{nombre}: «{clave}» debe ser un texto con contenido.")
    historia, datos = cruda["historia"], cruda["datos_curiosos"]
    if historia is not None and not _es_texto(historia):
        errores.append(f"{nombre}: «historia» es un texto o null, nunca vacío.")
    if not _lista_de_textos(datos):
        errores.append(f"{nombre}: «datos_curiosos» debe ser una lista de textos con contenido.")
    elif not (historia or datos):
        errores.append(f"{nombre}: necesita historia o datos curiosos.")
    if not _lista_de_textos(cruda["fuentes"]) or not cruda["fuentes"]:
        errores.append(f"{nombre}: «fuentes» necesita al menos una fuente (nunca vacía).")
    if not _lista_de_textos(cruda["notas_revision"]):
        errores.append(f"{nombre}: «notas_revision» debe ser una lista de textos.")
    if not _lista_de_textos(cruda.get("alias", [])):
        errores.append(f"{nombre}: «alias» debe ser una lista de textos con contenido.")
    publicables = [historia, *(datos if isinstance(datos, list) else [])]
    for texto in (t for t in publicables if isinstance(t, str)):
        if "*" in texto:
            errores.append(f"{nombre}: un texto publicable trae asterisco (marca interna).")
        if NUMERACION.match(texto):
            errores.append(f"{nombre}: un dato trae numeración «(n)»; va un dato por elemento.")


def _validar_marcas(cruda, nombre, errores):
    if cruda["confianza"] not in dict(CONFIANZAS_FICHA):
        opciones = ", ".join(dict(CONFIANZAS_FICHA))
        errores.append(f"{nombre}: «confianza» debe ser una de: {opciones}.")
    marcas = (
        "provisional",
        "publicada",
        *(("esperar_planilla",) if "esperar_planilla" in cruda else ()),
    )
    for clave in marcas:
        if not isinstance(cruda[clave], bool):
            errores.append(f"{nombre}: «{clave}» debe ser true o false.")
    es_baja = cruda["confianza"] == CONFIANZA_BAJA
    if es_baja and cruda["publicada"] is True and cruda["provisional"] is not True:
        errores.append(
            f"{nombre}: una ficha de confianza baja solo se publica con «provisional»: true."
        )
