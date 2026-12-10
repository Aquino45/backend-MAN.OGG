"""Aplicar las decisiones sobre la planilla evaluada: el paso 3 de los tres de la carga.

`aplicar_decisiones` guarda las filas que entran (las que `carga_planilla.evaluar` dejó listas o
las que se decidió conservar) y cuenta qué pasó con cada una.
"""

from django.db import transaction

from apps.censo.models import Arbol
from apps.censo.servicios.calidad_registro import aplicar
from apps.censo.servicios.resolver_campos import valores_sobre_existente
from apps.censo.servicios.resultados_carga import RegistroEnRevision, ResultadoCarga
from config.constantes.calidad import ESTADO_REGISTRO_EN_REVISION
from config.constantes.carga import CLASIFICACIONES_CON_PROBLEMA, DECISION_CONSERVAR
from config.constantes.general import SEPARADOR_DE_LINEAS
from config.constantes.geometrias import TOLERANCIA_MISMA_UBICACION_M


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
    """True si el árbol ya existe, es de campo y su ubicación se corrigió a mano en el panel."""
    return (
        existente is not None
        and not existente.demo
        and existente.ubicacion_editada_en_panel
        and existente.ubicacion is not None
    )


def _es_otra_ubicacion(de_la_planilla, del_panel):
    """True si la planilla trae una ubicación y no es la del panel (a menos de 1 cm)."""
    if de_la_planilla is None:
        return False
    return not de_la_planilla.equals_exact(del_panel, TOLERANCIA_MISMA_UBICACION_M)


def _guardar_fila(fila, catalogo, resultado, conservar_existentes=False):
    """Guarda la fila con su estado. Un árbol de ejemplo solo se reemplaza por una fila completa.

    Un duplicado de ubicación que se conserva entra siempre en revisión, con ese motivo.
    """
    codigo = fila.codigo
    existente = Arbol.todos.filter(codigo=codigo).first()
    valores = fila.valores
    if conservar_existentes and existente is not None and not existente.demo:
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
    if existente is not None and existente.demo:
        if motivos:
            resultado.ejemplo_sin_cambios.append(codigo)
            return
        resultado.ejemplo_reemplazados.append(codigo)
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
