"""Carga de la historia, los datos curiosos y las fuentes de las especies desde un .json.

Crea las especies que faltan con su ficha (la ingesta de planillas nunca las crea) y vincula a su
especie los árboles que ya existen y solo traen el nombre en la planilla. Valida el archivo
entero antes de guardar y no guarda nada si algo no sirve. Sin `actualizar` solo llena lo que
está vacío, así que nunca pisa lo editado en el panel. Ver `datos/README.md`.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.censo.models import Arbol, Especie
from apps.censo.selectores import texto_de
from apps.censo.servicios.resolver_campos import (
    CAMPOS_DE_NOMBRE,
    Resolutor,
    aplicar_textos,
)
from apps.censo.servicios.validar_especie import validar_nombres_de_ficha
from apps.core.normalizacion import lineas_de, normalizar
from config.constantes.catalogos import CONFIANZA_BAJA, CONFIANZAS_FICHA
from config.constantes.general import SEPARADOR_DE_LINEAS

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
"""Las claves exactas de cada ficha del archivo."""

NUMERACION = re.compile(r"^\s*\(\d+\)")
"""«(1)» al empezar un dato: la numeración del documento no va en el texto publicado."""


@dataclass
class ReporteHistorias:
    """Qué hizo (o haría, en ensayo) la carga."""

    archivo: str = ""
    creadas: int = 0
    actualizadas: int = 0
    omitidas: int = 0
    arboles_vinculados: int = 0
    pendientes: list = field(default_factory=list)


def cargar_historias(ruta, actualizar=False, seco=False):
    """Valida el archivo y guarda las fichas; con `seco` hace todo y deshace al final.

    Lanza ValueError, con todos los problemas juntos, y no guarda nada si algo no sirve.
    """
    ruta = Path(ruta)
    fichas = _validar(_leer(ruta))
    reporte = ReporteHistorias(archivo=str(ruta))
    with transaction.atomic():
        for ficha in fichas:
            _guardar_ficha(ficha, actualizar, reporte)
        _vincular_arboles(reporte)
        if seco:
            transaction.set_rollback(True)
    return reporte


def _leer(ruta):
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"No se pudo leer {ruta}: {error}") from error
    if not isinstance(contenido, dict) or not isinstance(contenido.get("fichas"), list):
        raise ValueError(f"No se pudo leer {ruta}: se esperaba un objeto con la lista «fichas».")
    return contenido["fichas"]


def _validar(crudas):
    errores, vistos, fichas = [], set(), []
    for posicion, cruda in enumerate(crudas, start=1):
        nombre = f"fichas[{posicion}]"
        antes = len(errores)
        if _tiene_las_claves(cruda, nombre, errores):
            _validar_textos(cruda, nombre, errores)
            _validar_marcas(cruda, nombre, errores)
            clave = normalizar(cruda.get("nombre_cientifico"))
            if clave in vistos:
                errores.append(f"{nombre}: el nombre científico está repetido en el archivo.")
            vistos.add(clave)
        if len(errores) == antes:
            fichas.append(cruda)
    if errores:
        raise ValueError("El archivo de historias no sirve:\n" + "\n".join(errores))
    return fichas


def _tiene_las_claves(cruda, nombre, errores):
    if not isinstance(cruda, dict):
        errores.append(f"{nombre}: se esperaba un objeto.")
        return False
    faltan, sobran = CLAVES_FICHA - cruda.keys(), cruda.keys() - CLAVES_FICHA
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
    for clave in ("provisional", "publicada"):
        if not isinstance(cruda[clave], bool):
            errores.append(f"{nombre}: «{clave}» debe ser true o false.")
    es_baja = cruda["confianza"] == CONFIANZA_BAJA
    if es_baja and cruda["publicada"] is True and cruda["provisional"] is not True:
        errores.append(
            f"{nombre}: una ficha de confianza baja solo se publica con «provisional»: true."
        )


def _datos_nuevos(ficha):
    publicada = ficha["publicada"]
    return {
        "nombre_cientifico": ficha["nombre_cientifico"],
        "nombre_comun": ficha["nombre_comun"],
        "historia": ficha["historia"],
        "datos_curiosos": SEPARADOR_DE_LINEAS.join(ficha["datos_curiosos"]),
        "fuente_ficha": SEPARADOR_DE_LINEAS.join(ficha["fuentes"]),
        "confianza_ficha": ficha["confianza"],
        "notas_revision": SEPARADOR_DE_LINEAS.join(ficha["notas_revision"]),
        "ficha_publicada": publicada,
        "publicacion_provisional": ficha["provisional"],
        "revisada": ficha["confianza"] != CONFIANZA_BAJA,
    }


def _guardar_ficha(ficha, actualizar, reporte):
    nuevos = _datos_nuevos(ficha)
    especie = Especie.objects.filter(nombre_cientifico__iexact=nuevos["nombre_cientifico"]).first()
    validar_nombres_de_ficha(nuevos | {"alias": ""}, especie)
    if especie is None:
        _guardar(Especie(**nuevos))
        reporte.creadas += 1
        return
    cambios = _cambios_en_existente(especie, nuevos, actualizar)
    for campo, valor in cambios.items():
        setattr(especie, campo, valor)
    if cambios:
        _guardar(especie)
        reporte.actualizadas += 1
    else:
        reporte.omitidas += 1


def _cambios_en_existente(especie, nuevos, actualizar):
    """Lo que cambia en una especie que ya existe: lo vacío (o todo el texto con `actualizar`).

    Lo publicado y su marca solo se ponen cuando la historia llega por primera vez: así lo que
    se despublicó o se editó en el panel no se vuelve a tocar.
    """
    textos = ("historia", "datos_curiosos", "confianza_ficha", "notas_revision", "nombre_comun")
    cambios = {}
    for campo in textos:
        actual = getattr(especie, campo)
        if (actualizar or not actual) and actual != nuevos[campo]:
            cambios[campo] = nuevos[campo]
    fuentes = lineas_de(especie.fuente_ficha)
    sumadas = [f for f in lineas_de(nuevos["fuente_ficha"]) if f not in fuentes]
    if sumadas:
        cambios["fuente_ficha"] = SEPARADOR_DE_LINEAS.join([*fuentes, *sumadas])
    if "historia" in cambios and not actualizar:
        cambios["ficha_publicada"] = nuevos["ficha_publicada"] or especie.ficha_publicada
        cambios["publicacion_provisional"] = nuevos["publicacion_provisional"]
    return cambios


def _guardar(especie):
    """Guarda con las mismas reglas del panel; si no valen, la carga entera se deshace."""
    try:
        especie.full_clean()
    except ValidationError as error:
        problemas = " ".join(sum(error.message_dict.values(), []))
        raise ValueError(f"Ficha «{especie.nombre_cientifico}»: {problemas}") from error
    especie.save()


def _vincular_arboles(reporte):
    """Pone la especie a los árboles que no la tienen y cuyo nombre de planilla ya se reconoce."""
    resolutor = Resolutor.desde_bd()
    for arbol in Arbol.objects.filter(especie__isnull=True):
        textos = {c: texto_de(arbol, c) for c in CAMPOS_DE_NOMBRE if texto_de(arbol, c)}
        if not textos:
            continue
        aplicar_textos(arbol, textos, resolutor)
        if arbol.especie is not None:
            arbol.save(update_fields=["especie", "valores_originales"])
            reporte.arboles_vinculados += 1
