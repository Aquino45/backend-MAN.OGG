"""Carga de la historia, los datos curiosos y las fuentes de las especies desde un .json.

Crea las especies que faltan con su ficha (la ingesta de planillas nunca las crea), suma los
alias y los sinónimos a las especies que ya existen y vincula a su especie los árboles que solo
traen el nombre en la planilla. Valida el archivo entero antes de guardar (ver
`historias_archivo.py`) y no guarda nada si algo no sirve. Sin `actualizar` solo llena lo que está
vacío, así que nunca pisa lo editado en el panel. Ver `datos/README.md`.
"""

from collections import defaultdict
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.censo.models import Arbol, Especie
from apps.censo.selectores import texto_de
from apps.censo.servicios.historias_archivo import leer_archivo
from apps.censo.servicios.resolver_campos import (
    CAMPOS_DE_NOMBRE,
    Resolutor,
    aplicar_textos,
)
from apps.censo.servicios.validar_especie import validar_nombres_de_ficha
from apps.core.normalizacion import lineas_de, normalizar
from config.constantes.catalogos import CONFIANZA_BAJA
from config.constantes.general import SEPARADOR_DE_LINEAS

NOMBRE_SIN_VERIFICAR = "por verificar"
"""El nombre científico con que la planilla marca un árbol sin identificar: nunca da especie."""

FORMATO_NOTA_ALIAS = "Alias «{alias}» agregado: {nota}"
FORMATO_PENDIENTE_SIN_ARBOLES = "{comun} (sin árboles con ese nombre todavía)"
FORMATO_PENDIENTE_VARIOS = "{comun} (varios nombres científicos en la planilla: {nombres})"


@dataclass
class ReporteHistorias:
    """Qué hizo (o haría, en ensayo) la carga."""

    archivo: str = ""
    creadas: int = 0
    actualizadas: int = 0
    omitidas: int = 0
    alias_agregados: int = 0
    arboles_vinculados: int = 0
    pendientes: list = field(default_factory=list)


def cargar_historias(ruta, actualizar=False, seco=False):
    """Valida el archivo y guarda las fichas; con `seco` hace todo y deshace al final.

    Lanza ValueError, con todos los problemas juntos, y no guarda nada si algo no sirve.
    """
    fichas, sinonimos = leer_archivo(ruta)
    reporte = ReporteHistorias(archivo=str(ruta))
    with transaction.atomic():
        sin_especie = _nombres_de_arboles_sin_especie()
        for ficha in fichas:
            _guardar_ficha(ficha, actualizar, reporte, sin_especie)
        for sinonimo in sinonimos:
            _sumar_sinonimo(sinonimo, reporte)
        _vincular_arboles(reporte)
        if seco:
            transaction.set_rollback(True)
    return reporte


def _guardar(especie):
    """Guarda con las mismas reglas del panel; si no valen, la carga entera se deshace."""
    try:
        especie.full_clean()
    except ValidationError as error:
        problemas = " ".join(sum(error.message_dict.values(), []))
        raise ValueError(f"Ficha «{especie.nombre_cientifico}»: {problemas}") from error
    especie.save()


def _sumar_lineas(texto, nuevas):
    """El texto «uno por línea» con las `nuevas` que le faltan (sin repetir, sin quitar nada)."""
    actuales = lineas_de(texto)
    conocidas = {normalizar(linea) for linea in actuales}
    sumadas = []
    for linea in nuevas:
        if normalizar(linea) not in conocidas:
            sumadas.append(linea.strip())
            conocidas.add(normalizar(linea))
    return SEPARADOR_DE_LINEAS.join([*actuales, *sumadas]), sumadas


# --- fichas ----------------------------------------------------------------------------------


def _datos_nuevos(ficha):
    return {
        "nombre_cientifico": ficha["nombre_cientifico"],
        "nombre_comun": ficha["nombre_comun"],
        "alias": SEPARADOR_DE_LINEAS.join(ficha["alias"]),
        "historia": ficha["historia"],
        "datos_curiosos": SEPARADOR_DE_LINEAS.join(ficha["datos_curiosos"]),
        "fuente_ficha": SEPARADOR_DE_LINEAS.join(ficha["fuentes"]),
        "confianza_ficha": ficha["confianza"],
        "notas_revision": SEPARADOR_DE_LINEAS.join(ficha["notas_revision"]),
        "ficha_publicada": ficha["publicada"],
        "publicacion_provisional": ficha["provisional"],
        "revisada": ficha["confianza"] != CONFIANZA_BAJA,
    }


def _guardar_ficha(ficha, actualizar, reporte, sin_especie):
    nuevos = _datos_nuevos(ficha)
    if ficha["esperar_planilla"]:
        nombre = _nombre_de_la_planilla(ficha, sin_especie, reporte)
        if nombre is None:
            return
        nuevos["nombre_cientifico"] = nombre
    especie = Especie.objects.filter(nombre_cientifico__iexact=nuevos["nombre_cientifico"]).first()
    validar_nombres_de_ficha(nuevos, especie)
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
    se despublicó o se editó en el panel no se vuelve a tocar. Fuentes y alias solo se suman.
    """
    textos = ("historia", "datos_curiosos", "confianza_ficha", "notas_revision", "nombre_comun")
    cambios = {}
    for campo in textos:
        actual = getattr(especie, campo)
        if (actualizar or not actual) and actual != nuevos[campo]:
            cambios[campo] = nuevos[campo]
    for campo, nuevas in (("fuente_ficha", nuevos["fuente_ficha"]), ("alias", nuevos["alias"])):
        texto, sumadas = _sumar_lineas(getattr(especie, campo), lineas_de(nuevas))
        if sumadas:
            cambios[campo] = texto
    if "historia" in cambios and not actualizar:
        cambios["ficha_publicada"] = nuevos["ficha_publicada"] or especie.ficha_publicada
        cambios["publicacion_provisional"] = nuevos["publicacion_provisional"]
    return cambios


# --- fichas que esperan su planilla -----------------------------------------------------------


def _nombres_de_arboles_sin_especie():
    """Los nombres de los árboles sin especie: `{común: {científico: texto de la planilla}}`.

    Las claves van normalizadas y el texto, como lo escribió la planilla. Los «Por verificar» no
    cuentan.
    """
    nombres = defaultdict(dict)
    for arbol in Arbol.objects.filter(especie__isnull=True):
        comun, cientifico = texto_de(arbol, "nombre_comun"), texto_de(arbol, "nombre_cientifico")
        if comun and cientifico and normalizar(cientifico) != NOMBRE_SIN_VERIFICAR:
            nombres[normalizar(comun)].setdefault(normalizar(cientifico), cientifico)
    return nombres


def _nombre_de_la_planilla(ficha, sin_especie, reporte):
    """El nombre científico exacto de la planilla; None (y queda pendiente) si no hay uno solo."""
    cientificos = {}
    for nombre in (ficha["nombre_comun"], *ficha["alias"]):
        cientificos.update(sin_especie.get(normalizar(nombre), {}))
    comun = ficha["nombre_comun"]
    if len(cientificos) == 1:
        return next(iter(cientificos.values()))
    if cientificos:
        nombres = ", ".join(sorted(cientificos.values()))
        reporte.pendientes.append(FORMATO_PENDIENTE_VARIOS.format(comun=comun, nombres=nombres))
    else:
        reporte.pendientes.append(FORMATO_PENDIENTE_SIN_ARBOLES.format(comun=comun))
    return None


# --- sinónimos y vínculos ---------------------------------------------------------------------


def _sumar_sinonimo(sinonimo, reporte):
    """Suma los alias a una especie que ya existe, con una nota interna; no repite nada."""
    especie = Especie.objects.filter(nombre_cientifico__iexact=sinonimo["de"]).first()
    if especie is None:
        raise ValueError(
            f"Sinónimo «{sinonimo['alias'][0]}»: la especie «{sinonimo['de']}» no existe."
        )
    alias, sumados = _sumar_lineas(especie.alias, sinonimo["alias"])
    if not sumados:
        return
    validar_nombres_de_ficha(
        {"nombre_cientifico": especie.nombre_cientifico, "alias": alias}, especie
    )
    notas = [FORMATO_NOTA_ALIAS.format(alias=a, nota=sinonimo["nota"]) for a in sumados]
    especie.alias = alias
    especie.notas_revision, _ = _sumar_lineas(especie.notas_revision, notas)
    _guardar(especie)
    reporte.alias_agregados += len(sumados)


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
