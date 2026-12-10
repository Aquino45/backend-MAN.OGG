"""Las medidas contra sus rangos: cuándo un número está fuera y cómo queda anotado."""

from decimal import Decimal, InvalidOperation

from config.constantes.calidad import (
    ETIQUETAS_CAMPOS_CALIDAD,
    FORMATO_NOTA_MEDIDA_FUERA_DE_RANGO,
    RANGOS_MEDIDAS,
    TEXTO_RANGO_DESDE,
    TEXTO_RANGO_HASTA,
    TEXTO_RANGO_MAS_DE,
)
from config.constantes.planilla import SEPARADOR_NOTAS


def a_numero(valor):
    """El valor como Decimal, o None si no es un número finito."""
    if isinstance(valor, bool):
        return None
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        return None
    return numero if numero.is_finite() else None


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


def pasar_a_nota_las_medidas_fuera_de_rango(arbol):
    """Una medida opcional fuera de su rango no se guarda: queda como nota en `observaciones`.

    No bloquea el registro (decisión del stakeholder, 09/12/2026). Repetirlo no cambia nada.
    """
    notas = []
    for campo in RANGOS_MEDIDAS:
        numero = a_numero(getattr(arbol, campo))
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
