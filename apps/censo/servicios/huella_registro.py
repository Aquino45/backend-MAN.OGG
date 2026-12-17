"""Lo que decide a mano un editor frente a la regla de calidad: aprobar o retener un árbol.

Una aprobación manual vale mientras no cambien los datos que mira la regla: se guarda una
«huella» de ellos y, mientras la huella coincida, la regla no devuelve el árbol a revisión (ni una
nueva carga de planilla ni `recalcular_calidad`). Si cambia un dato, la aprobación se descarta y
la regla decide de nuevo. Un árbol enviado a revisión a mano sigue en revisión hasta que alguien
lo apruebe. Este módulo no importa `calidad_registro`: lo usa `aplicar`.
"""

import hashlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from apps.censo.selectores.textos import texto_de
from apps.core.normalizacion import normalizar
from config.constantes.calidad import CAMPOS_OBLIGATORIOS_CALIDAD, RANGOS_MEDIDAS
from config.constantes.catalogos import CAMPOS_TEXTO_RESUELTOS
from config.constantes.revision_manual import FORMATO_MOTIVO_MANUAL

CAMPOS_DE_LA_APROBACION = ("aprobado_en", "aprobado_por", "huella_aprobacion", "motivos_aprobados")
DECIMALES_UBICACION_HUELLA = 2
"""Se compara la ubicación al centímetro: una diferencia menor no es un dato distinto."""


@dataclass(frozen=True)
class MotivoManual:
    """El motivo que puso un editor al enviar un árbol a revisión (se ve como los demás)."""

    porque: str
    campo: str = "revision_manual"

    def __str__(self):
        return self.porque


def huella_de(arbol, textos_no_numericos=None):
    """Resumen estable de los datos que mira la regla de calidad en `arbol`."""
    partes = []
    for campo in (*CAMPOS_OBLIGATORIOS_CALIDAD, *RANGOS_MEDIDAS):
        valor = texto_de(arbol, campo) if campo in CAMPOS_TEXTO_RESUELTOS else getattr(arbol, campo)
        partes.append(f"{campo}={_canonico(campo, valor)}")
    partes.append(f"ubicacion={_ubicacion(arbol)}")
    partes.append(f"sector={arbol.sector_id}")
    partes.append(f"muerto={bool(arbol.es_muerto)}")
    partes += [
        f"texto:{campo}={texto}" for campo, texto in sorted((textos_no_numericos or {}).items())
    ]
    return hashlib.sha256("|".join(partes).encode("utf-8")).hexdigest()


def decidir_a_mano(arbol, previo, motivos, textos_no_numericos=None):
    """Los motivos finales de `arbol` después de lo que un editor decidió a mano sobre `previo`.

    `previo` es el árbol ya guardado (o el mismo `arbol`). Una aprobación vigente deja la lista
    vacía y copia la aprobación al `arbol`; una retención manual suma su motivo; una aprobación
    con datos cambiados se descarta.
    """
    if (previo.motivo_revision_manual or "").strip():
        arbol.motivo_revision_manual = previo.motivo_revision_manual
        return [
            *motivos,
            MotivoManual(FORMATO_MOTIVO_MANUAL.format(motivo=arbol.motivo_revision_manual)),
        ]
    if previo.aprobado_en is None:
        return motivos
    if previo.huella_aprobacion == huella_de(arbol, textos_no_numericos):
        for campo in CAMPOS_DE_LA_APROBACION:
            setattr(arbol, campo, getattr(previo, campo))
        return []
    descartar_aprobacion(arbol)
    return motivos


def descartar_aprobacion(arbol):
    """Deja al árbol sin aprobación (el historial conserva la que tuvo)."""
    arbol.aprobado_en, arbol.aprobado_por = None, None
    arbol.huella_aprobacion, arbol.motivos_aprobados = "", ""


def _canonico(campo, valor):
    if valor is None:
        return ""
    if campo in RANGOS_MEDIDAS:
        try:
            numero = Decimal(str(valor).strip().replace(",", "."))
        except InvalidOperation:
            return normalizar(valor)
        return format(numero.normalize(), "f") if numero.is_finite() else normalizar(valor)
    return normalizar(valor)


def _ubicacion(arbol):
    if arbol.ubicacion is None:
        return ""
    x, y = arbol.ubicacion.coords[:2]
    return f"{round(x, DECIMALES_UBICACION_HUELLA)},{round(y, DECIMALES_UBICACION_HUELLA)}"
