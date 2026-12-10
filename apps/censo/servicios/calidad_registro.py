"""Regla de calidad del registro: un árbol sale en la web («publicado») o queda «en revisión».

`evaluar` es pura: recibe el árbol, el catálogo ya leído y el polígono de su sector, y devuelve
los motivos por los que no se puede publicar (vacía = publicable). `aplicar` pone el estado y los
motivos en el árbol; todo camino de escritura la llama antes de guardar. El estado nunca se edita a
mano.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.censo.models import Arbol, ValorCatalogo
from apps.censo.servicios.normalizacion import normalizar
from apps.censo.servicios.resolver_campos import RELACIONES_DEL_ARBOL, texto_de
from config.constantes.calidad import (
    AVISO_CATALOGO_SIN_CARGAR,
    CAMPOS_OBLIGATORIOS_CALIDAD,
    ESTADO_REGISTRO_EN_REVISION,
    ESTADO_REGISTRO_PUBLICADO,
    ETIQUETAS_CAMPOS_CALIDAD,
    FORMATO_NOTA_MEDIDA_FUERA_DE_RANGO,
    MOTIVO_ARBOL_MUERTO,
    MOTIVO_FALTA_DATO,
    MOTIVO_FUERA_DE_RANGO,
    MOTIVO_FUERA_DEL_SECTOR,
    MOTIVO_HISTORIAL_RECALCULO_CALIDAD,
    MOTIVO_NO_ES_NUMERO,
    NOMBRE_HOJA_MUERTOS,
    RANGOS_MEDIDAS,
    TEXTO_RANGO_DESDE,
    TEXTO_RANGO_HASTA,
    TEXTO_RANGO_MAS_DE,
    TIPO_INDIVIDUO_MUERTO,
)
from config.constantes.catalogos import CAMPOS_CATALOGADOS, CAMPOS_TEXTO_RESUELTOS
from config.constantes.general import SEPARADOR_DE_LINEAS
from config.constantes.geometrias import TOLERANCIA_FUERA_DE_SECTOR_M
from config.constantes.planilla import SEPARADOR_NOTAS

CAMPOS_EVALUADOS = (
    *CAMPOS_OBLIGATORIOS_CALIDAD,
    *(campo for campo in RANGOS_MEDIDAS if campo not in CAMPOS_OBLIGATORIOS_CALIDAD),
)
"""Los obligatorios (vacíos o no) y las medidas con rango (solo si traen un valor)."""

CAMPOS_DEL_ESTADO = [
    "estado_registro",
    "motivos_revision",
    "co2_simulado",
    "es_muerto",
    "observaciones",
    *RANGOS_MEDIDAS,
]
"""Lo único que cambia la regla al actualizar un árbol guardado: su estado, si es muerto y las
medidas fuera de rango, que pasan a una nota en `observaciones`."""


@dataclass(frozen=True)
class Motivo:
    """Por qué un registro no se puede publicar: el campo y el porqué, en lenguaje simple."""

    campo: str
    porque: str

    def __str__(self):
        return self.porque


@dataclass
class ReporteRecalculo:
    """Resultado de recalcular el estado de todos los árboles."""

    revisados: int = 0
    publicados: int = 0
    en_revision: int = 0
    cambiaron: int = 0
    catalogos_sin_cargar: list[str] | None = None


def cargar_catalogo():
    """El catálogo como `{campo: {valores normalizados}}`. Un valor inactivo también cuenta."""
    catalogo = {}
    for campo, valor in ValorCatalogo.objects.values_list("campo", "valor"):
        catalogo.setdefault(campo, set()).add(normalizar(valor))
    return catalogo


def campos_sin_catalogo(catalogo):
    """Los campos con lista desplegable que no tienen ningún valor en el catálogo."""
    return [campo for campo in CAMPOS_CATALOGADOS if not catalogo.get(campo)]


def aviso_catalogo_sin_cargar(catalogo):
    """«Catálogo sin cargar en: …», o None si todos los campos tienen catálogo."""
    campos = campos_sin_catalogo(catalogo)
    return AVISO_CATALOGO_SIN_CARGAR.format(campos=", ".join(campos)) if campos else None


def evaluar(arbol, catalogo=None, geom_sector=None, textos_no_numericos=None):
    """Los motivos por los que `arbol` no se puede publicar (lista vacía = publicable).

    `catalogo` es `{campo: {valores normalizados}}`. Un valor fuera del catálogo ya no manda a
    revisión: solo se informa (`valores_fuera_del_catalogo`).
    `geom_sector` es el polígono del sector en UTM; sin él no se mira la ubicación contra el
    sector. `textos_no_numericos` es `{campo: texto}` de lo que llegó donde va un número.
    """
    catalogo = catalogo or {}
    textos = textos_no_numericos or {}
    motivos = []
    for campo in CAMPOS_EVALUADOS:
        if campo in textos:
            motivos.append(_motivo(campo, MOTIVO_NO_ES_NUMERO, texto=textos[campo]))
        elif _vacio(_valor_de(arbol, campo)):
            if campo in CAMPOS_OBLIGATORIOS_CALIDAD:
                motivos.append(_motivo(campo, MOTIVO_FALTA_DATO))
        elif campo in RANGOS_MEDIDAS:
            motivos += _motivos_de_medida(campo, getattr(arbol, campo))
    motivos += _motivos_de_sector(arbol, geom_sector)
    if es_arbol_muerto(arbol):
        motivos.append(Motivo("tipo_individuo", MOTIVO_ARBOL_MUERTO))
    return motivos


def es_arbol_muerto(arbol):
    """True si el árbol es de tipo «Muerto» o viene de la hoja de los muertos."""
    tipo = normalizar(_valor_de(arbol, "tipo_individuo"))
    hoja = normalizar(arbol.hoja_origen)
    es_del_tipo = tipo == normalizar(TIPO_INDIVIDUO_MUERTO)
    return es_del_tipo or hoja == normalizar(NOMBRE_HOJA_MUERTOS)


def aplicar(arbol, catalogo=None, geom_sector=None, textos_no_numericos=None):
    """Pone en el árbol su estado y sus motivos (uno por línea) y devuelve los motivos.

    También normaliza `co2_simulado`: sin ningún CO₂ queda en falso; con CO₂ se respeta lo que ya
    tiene.

    Sin `catalogo` o sin `geom_sector` los lee de la BD. Es lo que se llama antes de guardar.
    """
    if catalogo is None:
        catalogo = cargar_catalogo()
    if geom_sector is None and arbol.sector_id is not None:
        geom_sector = arbol.sector.geom
    _pasar_a_nota_las_medidas_fuera_de_rango(arbol)
    motivos = evaluar(arbol, catalogo, geom_sector, textos_no_numericos)
    arbol.es_muerto = es_arbol_muerto(arbol)
    arbol.estado_registro = ESTADO_REGISTRO_EN_REVISION if motivos else ESTADO_REGISTRO_PUBLICADO
    arbol.motivos_revision = SEPARADOR_DE_LINEAS.join(str(motivo) for motivo in motivos)
    _normalizar_co2_simulado(arbol)
    return motivos


def _pasar_a_nota_las_medidas_fuera_de_rango(arbol):
    """Una medida opcional fuera de su rango no se guarda: queda como nota en `observaciones`.

    No bloquea el registro (decisión del stakeholder, 09/12/2026). Repetirlo no cambia nada.
    """
    notas = []
    for campo in RANGOS_MEDIDAS:
        numero = _a_numero(getattr(arbol, campo))
        rango = None if numero is None else rango_incumplido(campo, numero)
        if rango is not None:
            valor = f"{numero:f}"
            valor = valor.rstrip("0").rstrip(".") if "." in valor else valor
            etiqueta = ETIQUETAS_CAMPOS_CALIDAD[campo]
            notas.append(
                FORMATO_NOTA_MEDIDA_FUERA_DE_RANGO.format(
                    etiqueta=etiqueta, valor=valor, rango=rango
                )
            )
            setattr(arbol, campo, None)
    if notas:
        partes = [arbol.observaciones, *notas]
        arbol.observaciones = SEPARADOR_NOTAS.join(p for p in partes if p)


def _normalizar_co2_simulado(arbol):
    """Sin CO₂ no hay nada simulado."""
    hay_co2 = arbol.co2_almacenado_kg is not None or arbol.co2_captura_anual_kg is not None
    if not hay_co2:
        arbol.co2_simulado = False


def buscar_duplicado_por_ubicacion(codigo, ubicacion, nombre_cientifico):
    """Código de otro árbol vigente con la misma ubicación exacta y la misma especie, o None."""
    if ubicacion is None or not (nombre_cientifico or "").strip():
        return None
    otros = Arbol.objects.filter(
        ubicacion=ubicacion, especie__nombre_cientifico__iexact=nombre_cientifico
    )
    return otros.exclude(codigo=codigo).values_list("codigo", flat=True).first()


def recalcular_calidad():
    """Evalúa todos los árboles (también los de la papelera) y guarda solo los que cambian.

    Se puede repetir: la segunda vez no cambia nada. Es lo que se corre después de la migración
    y cuando cambia el catálogo.
    """
    catalogo = cargar_catalogo()
    reporte = ReporteRecalculo(catalogos_sin_cargar=campos_sin_catalogo(catalogo))
    with transaction.atomic():
        arboles = Arbol.todos.select_related("sector", *RELACIONES_DEL_ARBOL)
        for arbol in arboles.order_by("codigo"):
            antes = _estado_de(arbol)
            aplicar(arbol, catalogo)
            reporte.revisados += 1
            if arbol.estado_registro == ESTADO_REGISTRO_PUBLICADO:
                reporte.publicados += 1
            else:
                reporte.en_revision += 1
            if _estado_de(arbol) != antes:
                arbol._change_reason = MOTIVO_HISTORIAL_RECALCULO_CALIDAD
                arbol.save(update_fields=CAMPOS_DEL_ESTADO)
                reporte.cambiaron += 1
    return reporte


def _estado_de(arbol):
    """Lo que la regla puede cambiar en un árbol guardado, para saber si hay que guardarlo."""
    return tuple(getattr(arbol, campo) for campo in CAMPOS_DEL_ESTADO)


def _vacio(valor):
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _valor_de(arbol, campo):
    """El dato del árbol; los nombres, estados y la brigada se leen como texto desde sus tablas."""
    return texto_de(arbol, campo) if campo in CAMPOS_TEXTO_RESUELTOS else getattr(arbol, campo)


def _motivo(campo, plantilla, **datos):
    etiqueta = ETIQUETAS_CAMPOS_CALIDAD[campo]
    return Motivo(campo, plantilla.format(etiqueta=etiqueta, **datos))


def rango_incumplido(campo, numero):
    """El rango permitido de la medida, en texto, si `numero` cae fuera de él; si no, None."""
    minimo, minimo_incluido, maximo = RANGOS_MEDIDAS[campo]
    debajo = numero < minimo or (numero == minimo and not minimo_incluido)
    if not (debajo or (maximo is not None and numero > maximo)):
        return None
    piezas = [(TEXTO_RANGO_DESDE if minimo_incluido else TEXTO_RANGO_MAS_DE).format(minimo=minimo)]
    if maximo is not None:
        piezas.append(TEXTO_RANGO_HASTA.format(maximo=maximo))
    return " ".join(piezas)


def _motivos_de_medida(campo, valor):
    """Motivo si la medida no es un número o cae fuera de su rango."""
    numero = _a_numero(valor)
    if numero is None:
        return [_motivo(campo, MOTIVO_NO_ES_NUMERO, texto=valor)]
    rango = rango_incumplido(campo, numero)
    if rango is not None:
        return [_motivo(campo, MOTIVO_FUERA_DE_RANGO, valor=format(numero, "f"), rango=rango)]
    return []


def _a_numero(valor):
    """El valor como Decimal, o None si no es un número finito."""
    if isinstance(valor, bool):
        return None
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        return None
    return numero if numero.is_finite() else None


def valores_fuera_del_catalogo(arbol, catalogo):
    """`[(campo, valor)]` de lo que el árbol trae y no está en el catálogo (comparado normalizado).

    Solo informa: no manda a revisión (decisión del stakeholder, 09/12/2026). Una referencia al
    catálogo siempre está en él; cuenta el texto que la planilla trajo y no se pudo resolver (queda
    en `valores_originales`).
    """
    fuera = []
    for campo in CAMPOS_CATALOGADOS:
        valor = texto_de(arbol, campo)
        permitidos = catalogo.get(campo)
        if permitidos and not _vacio(valor) and normalizar(valor) not in permitidos:
            fuera.append((campo, valor))
    return fuera


def _motivos_de_sector(arbol, geom_sector):
    """Una ubicación a más de la tolerancia del polígono de su sector manda a revisión."""
    if geom_sector is None or arbol.ubicacion is None:
        return []
    distancia_m = geom_sector.distance(arbol.ubicacion)
    if distancia_m <= TOLERANCIA_FUERA_DE_SECTOR_M:
        return []
    return [
        Motivo(
            "ubicacion",
            MOTIVO_FUERA_DEL_SECTOR.format(
                distancia_m=distancia_m,
                sector=arbol.sector_id,
                tolerancia_m=TOLERANCIA_FUERA_DE_SECTOR_M,
            ),
        )
    ]
