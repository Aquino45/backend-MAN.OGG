"""Lee la hoja de la brigada (.xlsx) y convierte sus valores; no toca la BD ni evalúa nada.

Solo mira los valores guardados: no se evalúa ninguna fórmula ni macro.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

from django.contrib.gis.geos import Point
from django.db import models
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries

from apps.censo.models import Arbol
from apps.censo.servicios.geometrias import en_rango
from config.constantes.carga import MENSAJE_CARGA_MUCHAS_FILAS
from config.constantes.general import SRID_MAPA, SRID_UTM_CENSO
from config.constantes.geometrias import (
    RANGO_LATITUD_CAMPUS_GRADOS,
    RANGO_LONGITUD_CAMPUS_GRADOS,
    RANGO_UTM_ESTE_M,
    RANGO_UTM_NORTE_M,
)
from config.constantes.planilla import (
    AVISO_CELDAS_CON_ERROR_DE_FORMULA,
    AVISO_COLUMNAS_COORDENADAS_CON_UTM,
    AVISO_HOJAS_IGNORADAS,
    CAMPO_COORDENADAS_NO_RECONOCIDAS,
    CAMPO_FILA_EN_HOJA,
    CAMPO_HOJA_ORIGEN,
    CAMPOS_DONDE_CERO_ES_SIN_DATO,
    CAMPOS_MINIMOS_PLANILLA,
    COLUMNAS_OPCIONALES_PLANILLA,
    COLUMNAS_PLANILLA,
    ENCABEZADOS_ALIAS_PLANILLA,
    ENCABEZADOS_LATITUD_PLANILLA,
    ENCABEZADOS_LONGITUD_PLANILLA,
    ERRORES_DE_FORMULA_EXCEL,
    FILA_ENCABEZADOS_PLANILLA,
    FORMATO_COORDENADAS_NO_RECONOCIDAS,
    FORMATOS_FECHA_PLANILLA,
    MENSAJE_FALTAN_COLUMNAS,
    MENSAJE_FALTAN_COLUMNAS_EN_HOJA,
    PATRON_ROTULO_SECTOR_PLANILLA,
    TEXTO_CELDA_VACIA_COORDENADAS,
)

CAMPOS_DECIMALES = {
    campo.name: campo
    for campo in Arbol._meta.get_fields()
    if isinstance(campo, models.DecimalField)
}
"""Campos decimales del modelo: de ellos salen los límites de dígitos (`max_digits`, etc.)."""

ENCABEZADO_POR_CAMPO = {
    campo: encabezado
    for encabezado, campo in {**COLUMNAS_PLANILLA, **COLUMNAS_OPCIONALES_PLANILLA}.items()
}
"""Inverso de COLUMNAS_PLANILLA y las opcionales, para nombrar la columna en los reportes."""


CAMPOS_DE_COORDENADAS = frozenset({"utm_este_m", "utm_norte_m"})
ENCABEZADOS_UTM = tuple(
    encabezado
    for campo in CAMPOS_DE_COORDENADAS
    for encabezado in (ENCABEZADO_POR_CAMPO[campo], *ENCABEZADOS_ALIAS_PLANILLA.get(campo, ()))
)
"""Los campos y los encabezados (con sus alias) de las coordenadas UTM de la planilla."""

CAMPOS_CONOCIDOS = tuple(COLUMNAS_PLANILLA.values())
"""Los campos que toda fila lleva: los que no tienen columna en la hoja valen None. Las columnas
opcionales (Grupo) solo entran si la hoja las trae."""


@dataclass
class PlanillaLeida:
    """Las filas de la hoja como vienen: `[(número de fila, {campo: valor})]`.

    `avisos` son los avisos de toda la planilla (no de una fila), por ejemplo que las columnas
    Latitud y Longitud traían valores UTM.
    """

    nombre_archivo: str
    filas: list
    catalogos: dict = field(default_factory=dict)
    avisos: list = field(default_factory=list)


def leer(origen, nombre_archivo=None, filas_maximas=None):
    """Lee las hojas de la brigada (.xlsx) desde una ruta o desde bytes (`bytes` o `BytesIO`).

    Se leen todas las hojas que traen las columnas mínimas; las demás (resúmenes, gráficos) se
    ignoran y se avisa cuáles. Solo mira los valores guardados: no se evalúa ninguna fórmula ni
    macro. Lanza ValueError con un mensaje claro si el archivo no sirve, ninguna hoja trae las
    columnas mínimas o hay más de `filas_maximas` filas declaradas.
    """
    if isinstance(origen, (str, Path)):
        ruta = Path(origen)
        if not ruta.is_file():
            raise ValueError(f"No existe el archivo: {ruta}")
        contenido, nombre = ruta.read_bytes(), nombre_archivo or ruta.name
    else:
        contenido = origen.getvalue() if isinstance(origen, BytesIO) else bytes(origen)
        nombre = nombre_archivo or ""
    libro_formulas, libro_valores = _abrir_libros(contenido, nombre)
    hojas, ignoradas = _hojas_con_registros(libro_formulas)
    declaradas = sum(hoja.max_row - FILA_ENCABEZADOS_PLANILLA for hoja, _ in hojas)
    if filas_maximas is not None and declaradas > filas_maximas:
        raise ValueError(MENSAJE_CARGA_MUCHAS_FILAS.format(filas=declaradas, maximo=filas_maximas))
    planilla = PlanillaLeida(nombre_archivo=nombre, filas=[])
    celdas_con_error, desplazamiento = 0, 0
    for hoja, columnas in hojas:
        filas, con_error = _leer_filas(hoja, libro_valores[hoja.title], columnas, desplazamiento)
        celdas_con_error += con_error
        planilla.avisos += _interpretar_coordenadas(filas, columnas)
        planilla.filas += filas
        for campo, valores in _leer_catalogos(hoja, columnas).items():
            planilla.catalogos.setdefault(campo, set()).update(valores)
        desplazamiento += hoja.max_row
    if celdas_con_error:
        planilla.avisos.append(AVISO_CELDAS_CON_ERROR_DE_FORMULA.format(cantidad=celdas_con_error))
    if ignoradas:
        planilla.avisos.append(AVISO_HOJAS_IGNORADAS.format(hojas=", ".join(ignoradas)))
    planilla.avisos = list(dict.fromkeys(planilla.avisos))
    return planilla


def _abrir_libros(contenido, nombre):
    """Abre el libro dos veces: con fórmulas (y validaciones) y con los valores guardados."""
    try:
        libro_formulas = load_workbook(BytesIO(contenido), data_only=False)
        libro_valores = load_workbook(BytesIO(contenido), data_only=True)
    except Exception as error:  # openpyxl lanza tipos distintos según qué esté roto
        raise ValueError(f"No se pudo abrir {nombre} como planilla de Excel: {error}") from error
    return libro_formulas, libro_valores


def _hojas_con_registros(libro):
    """`([(hoja, {campo: columna})], [nombres de las hojas ignoradas])`, en el orden del libro.

    Una hoja sirve si trae las columnas mínimas. Si ninguna sirve lanza ValueError con las
    columnas que le faltan a la que más se acerca.
    """
    hojas, ignoradas, faltantes_por_hoja = [], [], {}
    for hoja in libro.worksheets:
        columnas, faltan = _ubicar_columnas(hoja)
        if faltan:
            ignoradas.append(hoja.title)
            faltantes_por_hoja[hoja.title] = faltan
        else:
            hojas.append((hoja, columnas))
    if hojas:
        return hojas, ignoradas
    cercana = min(faltantes_por_hoja, key=lambda titulo: len(faltantes_por_hoja[titulo]))
    columnas = ", ".join(faltantes_por_hoja[cercana])
    if len(libro.worksheets) == 1:
        raise ValueError(MENSAJE_FALTAN_COLUMNAS.format(columnas=columnas))
    raise ValueError(MENSAJE_FALTAN_COLUMNAS_EN_HOJA.format(hoja=cercana, columnas=columnas))


def _ubicar_columnas(hoja):
    """`({campo: número de columna}, [encabezados que faltan])` buscando los encabezados por nombre.

    Cada campo se busca por su encabezado y después por sus alias. Las columnas opcionales entran
    solo si la hoja las trae; las ajenas se ignoran. En lugar del par UTM la hoja puede traer el par
    Latitud y Longitud: entran como los campos `latitud` y `longitud`, que
    `_interpretar_coordenadas` convierte. Faltan los encabezados de los campos mínimos y de las
    coordenadas.
    """
    posicion_por_encabezado = {
        str(celda.value).strip(): celda.column
        for celda in hoja[FILA_ENCABEZADOS_PLANILLA]
        if celda.value is not None
    }
    columnas = {}
    for encabezado, campo in {**COLUMNAS_PLANILLA, **COLUMNAS_OPCIONALES_PLANILLA}.items():
        for candidato in (encabezado, *ENCABEZADOS_ALIAS_PLANILLA.get(campo, ())):
            if candidato in posicion_por_encabezado:
                columnas[campo] = posicion_por_encabezado[candidato]
                break
    par_alternativo = _par_de_coordenadas(posicion_por_encabezado)
    faltan = [
        ENCABEZADO_POR_CAMPO[campo] for campo in CAMPOS_MINIMOS_PLANILLA if campo not in columnas
    ]
    if not par_alternativo:
        faltan += [
            ENCABEZADO_POR_CAMPO[campo]
            for campo in sorted(CAMPOS_DE_COORDENADAS)
            if campo not in columnas
        ]
    if faltan:
        return None, faltan
    return {**columnas, **(par_alternativo or {})}, []


def _par_de_coordenadas(posicion_por_encabezado):
    """`{latitud: columna, longitud: columna}` si la planilla trae el par sin UTM; si no, None."""
    if any(encabezado in posicion_por_encabezado for encabezado in ENCABEZADOS_UTM):
        return None
    par = {}
    for campo, encabezados in (
        ("latitud", ENCABEZADOS_LATITUD_PLANILLA),
        ("longitud", ENCABEZADOS_LONGITUD_PLANILLA),
    ):
        presentes = [e for e in encabezados if e in posicion_por_encabezado]
        if presentes:
            par[campo] = posicion_por_encabezado[presentes[0]]
    return par if len(par) == 2 else None


def _leer_catalogos(hoja, columnas):
    """Lee las listas de las validaciones de datos: {campo: {valores permitidos}}."""
    campo_por_columna = {columna: campo for campo, columna in columnas.items()}
    catalogos = {}
    for validacion in hoja.data_validations.dataValidation:
        formula = (validacion.formula1 or "").strip()
        if validacion.type != "list" or not (formula.startswith('"') and formula.endswith('"')):
            continue  # solo se leen las listas escritas dentro de la validación
        valores = {valor.strip() for valor in formula.strip('"').split(",") if valor.strip()}
        for rango in str(validacion.sqref).split():
            primera_columna, _, ultima_columna, _ = range_boundaries(rango)
            for columna in range(primera_columna, ultima_columna + 1):
                if columna in campo_por_columna:
                    catalogos.setdefault(campo_por_columna[columna], set()).update(valores)
    return catalogos


def _leer_filas(hoja_formulas, hoja_valores, columnas, desplazamiento):
    """`([(número de fila, {campo: valor guardado})], celdas con error de fórmula)` de la hoja.

    Solo entran las filas que tienen Sector. El número de fila es el de la hoja más el
    `desplazamiento` de las hojas anteriores, para que sea único en toda la planilla; la hoja y la
    fila de origen quedan anotadas en la fila. Una fórmula con error se lee como celda vacía.
    """
    filas, con_error = [], 0
    for fila_en_hoja in range(FILA_ENCABEZADOS_PLANILLA + 1, hoja_formulas.max_row + 1):
        fila = dict.fromkeys(CAMPOS_CONOCIDOS)
        for campo, columna in columnas.items():
            valor = hoja_valores.cell(row=fila_en_hoja, column=columna).value
            if isinstance(valor, str) and valor.strip() in ERRORES_DE_FORMULA_EXCEL:
                valor, con_error = None, con_error + 1
            fila[campo] = valor
        if texto_de(fila["sector"]) is not None:
            fila[CAMPO_HOJA_ORIGEN], fila[CAMPO_FILA_EN_HOJA] = hoja_formulas.title, fila_en_hoja
            filas.append((desplazamiento + fila_en_hoja, fila))
    return filas, con_error


# --- coordenadas en grados o con el rótulo equivocado ------------------------------------------


def _interpretar_coordenadas(filas, columnas):
    """Pasa las columnas Latitud y Longitud a `utm_este_m` y `utm_norte_m`; devuelve los avisos.

    Cada fila se lee sola: los grados WGS 84 del campus se convierten a UTM 18S; los valores de 6
    y 7 cifras se toman como UTM (el rótulo está mal) y la planilla avisa una vez; otra cosa deja
    la fila sin coordenadas, con su texto en `coordenadas_no_reconocidas`, para que vaya a revisión.
    """
    if "latitud" not in columnas:
        return []
    hubo_utm_con_rotulo_de_grados = False
    for _, datos in filas:
        primera, segunda = datos.pop("latitud"), datos.pop("longitud")
        este, norte, eran_utm = _coordenadas_utm_de(primera, segunda)
        datos["utm_este_m"], datos["utm_norte_m"] = este, norte
        hubo_utm_con_rotulo_de_grados |= eran_utm
        if este is None and (texto_de(primera) or texto_de(segunda)):
            datos[CAMPO_COORDENADAS_NO_RECONOCIDAS] = FORMATO_COORDENADAS_NO_RECONOCIDAS.format(
                primera=texto_de(primera) or TEXTO_CELDA_VACIA_COORDENADAS,
                segunda=texto_de(segunda) or TEXTO_CELDA_VACIA_COORDENADAS,
            )
    return [AVISO_COLUMNAS_COORDENADAS_CON_UTM] if hubo_utm_con_rotulo_de_grados else []


def _coordenadas_utm_de(primera, segunda):
    """`(este, norte, eran_utm)` de lo que traen las columnas Latitud y Longitud.

    Si no se reconocen (o falta alguna) devuelve `(None, None, False)`.
    """
    en_primera, en_segunda = _decimal_de(primera), _decimal_de(segunda)
    if en_primera is None or en_segunda is None:
        return None, None, False
    if en_rango(en_primera, RANGO_LATITUD_CAMPUS_GRADOS) and en_rango(
        en_segunda, RANGO_LONGITUD_CAMPUS_GRADOS
    ):
        punto = Point(float(en_segunda), float(en_primera), srid=SRID_MAPA)
        punto.transform(SRID_UTM_CENSO)
        return punto.x, punto.y, False
    if en_rango(en_primera, RANGO_UTM_ESTE_M, True) and en_rango(
        en_segunda, RANGO_UTM_NORTE_M, True
    ):
        return primera, segunda, True
    return None, None, False


def _decimal_de(valor):
    """El valor como Decimal (con coma o punto decimal), o None si está vacío o no es un número."""
    texto = texto_de(valor)
    if texto is None or isinstance(valor, bool):
        return None
    try:
        numero = Decimal(texto.replace(",", "."))
    except InvalidOperation:
        return None
    return numero if numero.is_finite() else None


# --- conversiones ------------------------------------------------------------


def a_json(valor):
    """El valor leído de una celda, listo para guardarse como JSON (las fechas, en ISO)."""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return str(valor)


def entero_sector(valor):
    """El número de sector de la celda: un número o el rótulo «S» + número («S01», «s 1»)."""
    texto = str(valor).strip()
    rotulado = re.fullmatch(PATRON_ROTULO_SECTOR_PLANILLA, texto, re.IGNORECASE)
    try:
        return int(Decimal(rotulado.group(1) if rotulado else texto))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"Sector no válido en la planilla: «{valor}».") from error


def texto_de(valor):
    """Texto sin espacios en los bordes; None si está vacío."""
    if valor is None:
        return None
    return str(valor).strip() or None


def numero_de(valor, campo):
    """Devuelve (Decimal o None, texto no válido o None). Vacío es None sin aviso.

    No es válido lo que no es número ni cabe en el campo decimal del modelo.
    """
    texto = texto_de(valor)
    if texto is None:
        return None, None
    try:
        numero = Decimal(texto.replace(",", "."))
    except InvalidOperation:
        return None, texto
    if isinstance(valor, bool) or not numero.is_finite() or not cabe(numero, campo):
        return None, texto
    if numero == 0 and campo in CAMPOS_DONDE_CERO_ES_SIN_DATO:
        return None, None
    return numero, None


def cabe(numero, campo):
    """True si el número cabe en el DecimalField del modelo (los campos sin modelo, siempre)."""
    campo_modelo = CAMPOS_DECIMALES.get(campo)
    if campo_modelo is None:
        return True
    try:
        redondeado = numero.quantize(Decimal(1).scaleb(-campo_modelo.decimal_places))
    except InvalidOperation:
        return False
    return len(redondeado.as_tuple().digits) <= campo_modelo.max_digits


def fecha_de(valor):
    """Devuelve (date o None, texto no válido o None). Vacío es None sin aviso."""
    if isinstance(valor, datetime):
        return valor.date(), None
    if isinstance(valor, date):
        return valor, None
    texto = texto_de(valor)
    if texto is None:
        return None, None
    for formato in FORMATOS_FECHA_PLANILLA:
        try:
            return datetime.strptime(texto, formato).date(), None
        except ValueError:
            continue
    return None, texto
