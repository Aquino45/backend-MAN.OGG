"""Carga de la planilla de la brigada en tres pasos que comparten la consola y el panel.

`lectura_planilla.leer` abre el .xlsx en memoria. `evaluar` les aplica la regla
de calidad (`calidad_registro`) y busca duplicados, sin escribir nada. `aplicar_decisiones` guarda
las filas que entran. El panel guarda el lote entre un paso y otro (`lote_carga`).
"""

import re

from django.contrib.gis.geos import Point
from django.db import transaction

from apps.censo.models import Arbol, Sector
from apps.censo.servicios.calidad_registro import (
    Motivo,
    aplicar,
    aviso_catalogo_sin_cargar,
    buscar_duplicado_por_ubicacion,
    cargar_catalogo,
    rango_incumplido,
    valores_fuera_del_catalogo,
)
from apps.censo.servicios.lectura_planilla import (
    ENCABEZADO_POR_CAMPO,
    entero_sector,
    fecha_de,
    numero_de,
    texto_de,
)
from apps.censo.servicios.resolver_campos import (
    Resolutor,
    nombre_cientifico_de,
    valores_sobre_existente,
)
from apps.censo.servicios.resultados_carga import (
    ArbolFueraDeSector,
    Evaluacion,
    FilaEvaluada,
    RegistroEnRevision,
    ResultadoCarga,
    ValorNoValido,
)
from config.constantes.calidad import (
    CO2_PLANILLA_ES_SIMULADO,
    ESTADO_REGISTRO_EN_REVISION,
    ETIQUETAS_CAMPOS_CALIDAD,
    MOTIVO_ARBOL_MUERTO,
    MOTIVO_DUPLICADO_CODIGO,
    MOTIVO_DUPLICADO_UBICACION,
    MOTIVO_FALTA_DATO,
)
from config.constantes.carga import (
    CLASIFICACION_CAMPOS_VACIOS,
    CLASIFICACION_DUPLICADO,
    CLASIFICACION_INCONSISTENTE,
    CLASIFICACION_LISTO,
    CLASIFICACIONES_CON_PROBLEMA,
    DECISION_CONSERVAR,
)
from config.constantes.catalogos import CAMPO_GRUPO
from config.constantes.general import PATRON_CODIGO_ARBOL, SEPARADOR_DE_LINEAS, SRID_UTM_CENSO
from config.constantes.geometrias import TOLERANCIA_MISMA_UBICACION_M
from config.constantes.panel import MENSAJE_CODIGO_EN_PAPELERA
from config.constantes.planilla import (
    CAMPO_COORDENADAS_NO_RECONOCIDAS,
    CAMPO_FILA_EN_HOJA,
    CAMPO_HOJA_ORIGEN,
    CAMPOS_CON_NOTA_PLANILLA,
    CAMPOS_NOTA_SIN_BLOQUEO_PLANILLA,
    CAMPOS_NUMERICOS_PLANILLA,
    COLUMNAS_PLANILLA,
    ENCABEZADO_COORDENADAS_NO_RECONOCIDAS,
    FORMATO_CODIGO_CALCULADO,
    FORMATO_NOTA_FUERA_DE_RANGO,
    FORMATO_NOTA_PLANILLA,
    HOJA_PLANILLA,
    SEPARADOR_NOTAS,
)

CAMPOS_SIN_COPIA_DIRECTA = frozenset(
    {"codigo", "sector", "fecha_registro", "observaciones", "control_registro"}
)
"""Campos con tratamiento propio; `control_registro` se lee pero no se guarda."""

CAMPOS_TEXTO = (
    frozenset(COLUMNAS_PLANILLA.values()) - CAMPOS_NUMERICOS_PLANILLA - CAMPOS_SIN_COPIA_DIRECTA
)
"""Campos de texto que se copian tal cual (sin espacios en los bordes) al modelo."""


# --- paso 2: evaluar ------------------------------------------------------------


def evaluar(planilla):
    """Evalúa todas las filas con la regla de calidad y la búsqueda de duplicados; no escribe.

    Una fila es «listo», «con campos vacíos» (solo le faltan datos), «inconsistente» (algún dato
    no sirve) o «duplicado» (su código se repite en el archivo, o comparte ubicación y especie con
    otro árbol). Lanza ValueError si falta un sector, un código no cumple el patrón o está en la
    papelera.
    """
    catalogo = cargar_catalogo()
    resolutor = Resolutor.desde_bd()
    evaluacion = Evaluacion(
        nombre_archivo=planilla.nombre_archivo,
        catalogo_calidad=catalogo,
        catalogo_sin_cargar=aviso_catalogo_sin_cargar(catalogo),
        avisos=list(planilla.avisos),
    )
    sectores = _cargar_sectores(planilla.filas)
    orden_en_sector, por_codigo, por_ubicacion = {}, {}, {}
    for numero_fila, datos in planilla.filas:
        id_sector = entero_sector(datos["sector"])
        orden_en_sector[id_sector] = orden_en_sector.get(id_sector, 0) + 1
        fila = _evaluar_fila(
            numero_fila, datos, planilla, sectores[id_sector], orden_en_sector, catalogo, resolutor
        )
        _marcar_duplicados(fila, por_codigo, por_ubicacion)
        evaluacion.filas.append(fila)
    return evaluacion


def _cargar_sectores(filas):
    """Trae de la BD los sectores que usa la planilla; falla si falta alguno."""
    ids = {entero_sector(fila["sector"]) for _, fila in filas}
    sectores = Sector.objects.in_bulk(ids)
    faltan = sorted(ids - set(sectores))
    if faltan:
        raise ValueError(
            "La planilla usa sectores que no están en la BD: "
            + ", ".join(str(id_sector) for id_sector in faltan)
            + ". Importa antes los sectores (importar_sectores)."
        )
    return sectores


def _evaluar_fila(numero_fila, datos, planilla, sector, orden_en_sector, catalogo, resolutor):
    """Convierte una fila en lo que se guardaría y le aplica la regla de calidad."""
    hoja, fila_en_hoja = _origen_de(datos, numero_fila)
    codigo = texto_de(datos["codigo"])
    calculado = codigo is None
    if calculado:
        codigo = FORMATO_CODIGO_CALCULADO.format(sector=sector.id, orden=orden_en_sector[sector.id])
    if not re.fullmatch(PATRON_CODIGO_ARBOL, codigo):
        raise ValueError(
            f"Hoja «{hoja}», fila {fila_en_hoja}: el código «{codigo}» no cumple el patrón."
        )
    if Arbol.todos.filter(codigo=codigo, eliminado_en__isnull=False).exists():
        raise ValueError(
            f"Hoja «{hoja}», fila {fila_en_hoja}: "
            + MENSAJE_CODIGO_EN_PAPELERA.format(codigo=codigo)
        )
    fila = FilaEvaluada(
        numero_fila, codigo, datos, {}, {}, [], CLASIFICACION_LISTO, codigo_calculado=calculado
    )
    valores = fila.valores
    valores.update({campo: texto_de(datos[campo]) for campo in CAMPOS_TEXTO})
    for campo in valores.keys() & planilla.catalogos.keys():
        if valores[campo] is not None and valores[campo] not in planilla.catalogos[campo]:
            fila.fuera_de_catalogo.append(
                ValorNoValido(codigo, ENCABEZADO_POR_CAMPO[campo], valores[campo])
            )
    notas = _leer_numeros(fila)
    valores["fecha_registro"], texto_fecha = fecha_de(datos["fecha_registro"])
    if texto_fecha is not None:
        encabezado = ENCABEZADO_POR_CAMPO["fecha_registro"]
        fila.fechas_no_validas.append(ValorNoValido(codigo, encabezado, texto_fecha))
    partes_observaciones = [texto_de(datos["observaciones"]), *notas]
    valores["observaciones"] = SEPARADOR_NOTAS.join(p for p in partes_observaciones if p) or None
    _poner_ubicacion(fila, sector)
    valores["sector"] = sector
    partes_fuente = [
        valores["brigada"],
        f"hoja {hoja} de {planilla.nombre_archivo}",
        f"fila {fila_en_hoja}",
    ]
    valores["fuente"] = ", ".join(parte for parte in partes_fuente if parte)
    valores["fila_origen"] = fila_en_hoja
    valores["co2_simulado"] = CO2_PLANILLA_ES_SIMULADO
    valores[CAMPO_GRUPO] = texto_de(datos.get(CAMPO_GRUPO))
    fila.valores, no_resueltos = resolutor.resolver_con_aviso(valores)
    fila.sin_resolver = [
        ValorNoValido(codigo, ENCABEZADO_POR_CAMPO[campo], texto) for campo, texto in no_resueltos
    ]
    candidato = Arbol(codigo=codigo, **fila.valores)
    motivos = aplicar(candidato, catalogo, sector.geom, fila.textos_no_numericos)
    for campo, valor in valores_fuera_del_catalogo(candidato, catalogo):
        ya_avisado = any(v.columna == ENCABEZADO_POR_CAMPO[campo] for v in fila.fuera_de_catalogo)
        if not ya_avisado:
            fila.fuera_de_catalogo.append(ValorNoValido(codigo, ENCABEZADO_POR_CAMPO[campo], valor))
    fila.motivos, fila.clasificacion = motivos, _clasificar(motivos)
    return fila


def _origen_de(datos, numero_fila):
    """`(hoja, fila en la hoja)`; sin esas notas (lotes viejos) vale la hoja clásica y el número."""
    return (
        datos.get(CAMPO_HOJA_ORIGEN) or HOJA_PLANILLA,
        datos.get(CAMPO_FILA_EN_HOJA) or numero_fila,
    )


def _leer_numeros(fila):
    """Pone en `fila.valores` los números; devuelve las notas para `observaciones`."""
    notas = []
    for campo in (c for c in COLUMNAS_PLANILLA.values() if c in CAMPOS_NUMERICOS_PLANILLA):
        fila.valores[campo], texto = numero_de(fila.datos[campo], campo)
        encabezado = ENCABEZADO_POR_CAMPO[campo]
        rango = None
        if fila.valores[campo] is not None and campo in CAMPOS_NOTA_SIN_BLOQUEO_PLANILLA:
            rango = rango_incumplido(campo, fila.valores[campo])
        if rango is not None:
            texto = texto_de(fila.datos[campo])
            fila.valores[campo] = None
            fila.numeros_no_validos.append(ValorNoValido(fila.codigo, encabezado, texto))
            notas.append(
                FORMATO_NOTA_FUERA_DE_RANGO.format(encabezado=encabezado, texto=texto, rango=rango)
            )
        elif texto is not None:
            fila.numeros_no_validos.append(ValorNoValido(fila.codigo, encabezado, texto))
            if campo not in CAMPOS_NOTA_SIN_BLOQUEO_PLANILLA:
                fila.textos_no_numericos[campo] = texto
            if campo in CAMPOS_CON_NOTA_PLANILLA:
                notas.append(FORMATO_NOTA_PLANILLA.format(encabezado=encabezado, texto=texto))
    return notas


def _poner_ubicacion(fila, sector):
    valores = fila.valores
    este, norte = valores.pop("utm_este_m"), valores.pop("utm_norte_m")
    valores["ubicacion"] = None
    if este is not None and norte is not None:
        valores["ubicacion"] = Point(float(este), float(norte), srid=SRID_UTM_CENSO)
    else:
        fila.sin_coordenadas = True
        sin_reconocer = fila.datos.get(CAMPO_COORDENADAS_NO_RECONOCIDAS)
        if sin_reconocer:
            fila.numeros_no_validos.append(
                ValorNoValido(fila.codigo, ENCABEZADO_COORDENADAS_NO_RECONOCIDAS, sin_reconocer)
            )
            fila.textos_no_numericos["ubicacion"] = sin_reconocer
    if valores["ubicacion"] is not None and not sector.geom.covers(valores["ubicacion"]):
        distancia_m = sector.geom.distance(valores["ubicacion"])
        fila.fuera_de_sector.append(ArbolFueraDeSector(fila.codigo, sector.id, distancia_m))


def _clasificar(motivos):
    """Sin motivos es listo; si solo faltan datos, campos vacíos; si no, inconsistente.

    «Árbol muerto» no es un problema de datos: el árbol está bien registrado y solo se revisa.
    """
    motivos = [motivo for motivo in motivos if str(motivo) != MOTIVO_ARBOL_MUERTO]
    if not motivos:
        return CLASIFICACION_LISTO
    if all(_es_falta_de_dato(motivo) for motivo in motivos):
        return CLASIFICACION_CAMPOS_VACIOS
    return CLASIFICACION_INCONSISTENTE


def _es_falta_de_dato(motivo):
    etiqueta = ETIQUETAS_CAMPOS_CALIDAD.get(motivo.campo)
    return etiqueta is not None and motivo.porque == MOTIVO_FALTA_DATO.format(etiqueta=etiqueta)


def _marcar_duplicados(fila, por_codigo, por_ubicacion):
    """Marca como duplicadas las filas con código repetido o con la ubicación y especie de otra."""
    if fila.codigo in por_codigo:
        primera = por_codigo[fila.codigo]
        fila.repetida = True
        for afectada in (primera, fila):
            afectada.clasificacion = CLASIFICACION_DUPLICADO
            afectada.duplicado = afectada.duplicado or Motivo(
                "codigo", MOTIVO_DUPLICADO_CODIGO.format(codigo=fila.codigo)
            )
        return
    por_codigo[fila.codigo] = fila
    ubicacion, especie = fila.valores["ubicacion"], nombre_cientifico_de(fila.valores)
    clave = (ubicacion.x, ubicacion.y, especie.lower()) if ubicacion and especie else None
    otro = por_ubicacion.get(clave) or buscar_duplicado_por_ubicacion(
        fila.codigo, ubicacion, especie
    )
    if otro:
        fila.duplicado_por_ubicacion = True
        fila.clasificacion = CLASIFICACION_DUPLICADO
        fila.duplicado = Motivo("ubicacion", MOTIVO_DUPLICADO_UBICACION.format(otro=otro))
    elif clave:
        por_ubicacion[clave] = fila.codigo


# --- paso 3: aplicar las decisiones ------------------------------------------------------------


def aplicar_decisiones(evaluacion, decisiones, conservar_existentes=False):
    """Guarda las filas que entran y devuelve qué pasó con cada una.

    `decisiones` es `{número de fila: conservar | descartar}`. Una fila lista entra sin decisión;
    una con campos vacíos, inconsistente o duplicada solo si se conserva. Todo lo que se guarda
    pasa por la regla de calidad, así que entra publicado o en revisión. Con `conservar_existentes`
    (el panel), una celda vacía no borra el dato de un árbol que ya existe.
    """
    resultado = ResultadoCarga()
    with transaction.atomic():
        for fila in evaluacion.filas:
            decision = decisiones.get(fila.numero_fila)
            sin_problema = fila.clasificacion not in CLASIFICACIONES_CON_PROBLEMA
            if decision == DECISION_CONSERVAR or (decision is None and sin_problema):
                _guardar_fila(fila, evaluacion.catalogo_calidad, resultado, conservar_existentes)
            else:
                resultado.no_incorporados.append(fila.codigo)
    return resultado


def _gana_el_panel(existente):
    """True si el árbol ya existe y su ubicación se corrigió a mano en el panel."""
    return (
        existente is not None
        and existente.ubicacion_editada_en_panel
        and existente.ubicacion is not None
    )


def _es_otra_ubicacion(de_la_planilla, del_panel):
    """True si la planilla trae una ubicación y no es la del panel (a menos de 1 cm)."""
    if de_la_planilla is None:
        return False
    return not de_la_planilla.equals_exact(del_panel, TOLERANCIA_MISMA_UBICACION_M)


def _guardar_fila(fila, catalogo, resultado, conservar_existentes=False):
    """Guarda la fila con su estado.

    Un duplicado de ubicación que se conserva entra siempre en revisión, con ese motivo.
    """
    codigo = fila.codigo
    existente = Arbol.todos.filter(codigo=codigo).first()
    valores = fila.valores
    if conservar_existentes and existente is not None:
        valores = valores_sobre_existente(existente, fila.valores)
    if _gana_el_panel(existente):
        valores = {**valores, "ubicacion": existente.ubicacion}
        if _es_otra_ubicacion(fila.valores["ubicacion"], existente.ubicacion):
            resultado.ubicaciones_del_panel.append(codigo)
    candidato = Arbol(codigo=codigo, **valores)
    motivos = aplicar(candidato, catalogo, fila.valores["sector"].geom, fila.textos_no_numericos)
    if fila.duplicado_por_ubicacion:
        motivos = [*motivos, fila.duplicado]
        candidato.estado_registro = ESTADO_REGISTRO_EN_REVISION
        candidato.motivos_revision = SEPARADOR_DE_LINEAS.join(str(m) for m in motivos)
    estado = {
        "estado_registro": candidato.estado_registro,
        "motivos_revision": candidato.motivos_revision,
        "co2_simulado": candidato.co2_simulado,
    }
    _, creado = Arbol.todos.update_or_create(codigo=codigo, defaults={**valores, **estado})
    if creado:
        resultado.creados += 1
    else:
        resultado.actualizados += 1
    if motivos:
        resultado.en_revision.append(RegistroEnRevision(codigo, [str(m) for m in motivos]))
    else:
        resultado.publicados.append(codigo)
