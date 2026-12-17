"""Publica los árboles muertos que solo estaban en revisión por estar muertos.

Antes la regla de calidad mandaba a revisión a todo árbol muerto con el motivo «Árbol muerto».
Ya no lo hace: un muerto con datos válidos se publica (la API pública no lo muestra, solo lo
cuenta `/conteos`). Este servicio pone al día lo que quedó guardado:

- Muerto en revisión cuyo único motivo era «Árbol muerto»: se vuelve a evaluar con la regla de
  hoy y, si no hay otro problema, se publica; si lo hay, queda en revisión con esos motivos.
- Muerto con otros motivos: solo pierde la línea «Árbol muerto» y sigue en revisión.

No toca a los vivos ni a los ya publicados, no cambia ningún otro campo y se puede repetir.
No usa `recalcular_calidad`, que revalúa todo el censo.
"""

from dataclasses import dataclass

from django.db import transaction

from apps.censo.models import Arbol
from apps.censo.servicios.calidad_registro import cargar_catalogo, evaluar
from apps.core.normalizacion import normalizar
from config.constantes.calidad import (
    ESTADO_REGISTRO_EN_REVISION,
    ESTADO_REGISTRO_PUBLICADO,
    MOTIVO_HISTORICO_ARBOL_MUERTO,
)
from config.constantes.general import SEPARADOR_DE_LINEAS

MOTIVO_HISTORIAL = "Árbol muerto con datos válidos: ya no se revisa por estar muerto"


@dataclass
class ReportePublicarMuertos:
    revisados: int = 0
    publicados: int = 0
    siguen_en_revision: int = 0
    linea_quitada: int = 0


@transaction.atomic
def publicar_muertos(*, escribir=True):
    """Aplica la regla a los muertos en revisión; con `escribir=False` todo se deshace al final."""
    reporte = ReportePublicarMuertos()
    catalogo = cargar_catalogo()
    muertos = Arbol.objects.filter(es_muerto=True, estado_registro=ESTADO_REGISTRO_EN_REVISION)
    for arbol in muertos.select_related("sector").order_by("codigo"):
        lineas = [linea for linea in (arbol.motivos_revision or "").splitlines() if linea.strip()]
        sin_la_linea = [linea for linea in lineas if not _es_el_motivo_viejo(linea)]
        if len(sin_la_linea) == len(lineas):
            continue
        reporte.revisados += 1
        if sin_la_linea:
            arbol.motivos_revision = SEPARADOR_DE_LINEAS.join(sin_la_linea)
            reporte.linea_quitada += 1
        else:
            motivos = evaluar(arbol, catalogo, arbol.sector.geom if arbol.sector_id else None)
            arbol.motivos_revision = SEPARADOR_DE_LINEAS.join(str(motivo) for motivo in motivos)
            if motivos:
                reporte.siguen_en_revision += 1
            else:
                arbol.estado_registro = ESTADO_REGISTRO_PUBLICADO
                reporte.publicados += 1
        arbol._change_reason = MOTIVO_HISTORIAL
        arbol.save(update_fields=["estado_registro", "motivos_revision"])
    if not escribir:
        transaction.set_rollback(True)
    return reporte


def _es_el_motivo_viejo(linea):
    return normalizar(linea) == normalizar(MOTIVO_HISTORICO_ARBOL_MUERTO)
