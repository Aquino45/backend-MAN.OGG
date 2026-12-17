"""Textos y nombres de la aprobación y el envío a revisión hechos a mano desde el panel."""

CAMPO_CONFIRMAR_REVISION = "confirmar_revision_manual"
CAMPO_ASUMO_REVISION = "asumo_revision_manual"
CAMPO_MOTIVO_REVISION = "motivo_revision_manual"
"""Campos del formulario de confirmación de las dos acciones."""

PLANTILLA_CONFIRMAR_REVISION = "admin/censo/arbol/confirmar_revision_manual.html"

DESCRIPCION_ACCION_APROBAR = "Aprobar y sacar de revisión"
DESCRIPCION_ACCION_ENVIAR = "Enviar a revisión"

TITULO_APROBAR = "Aprobar y sacar de revisión"
TITULO_ENVIAR = "Enviar a revisión"

MOTIVO_HISTORIAL_APROBACION = "Aprobado a mano: {activos} motivo(s) activo(s)"
MOTIVO_HISTORIAL_ENVIO = "Enviado a revisión a mano"
"""Motivos que quedan en el historial del árbol (el campo admite 100 caracteres)."""

FORMATO_MOTIVO_MANUAL = "Revisión manual: {motivo}"
"""Cómo se ve el motivo manual entre los motivos de revisión del árbol."""

TEXTO_SIN_MOTIVOS_ACTIVOS = "sin motivos activos"
FORMATO_BLOQUE_APROBADO = "Aprobado a mano por {usuario} el {fecha}. Motivos que tenía: {motivos}."
FORMATO_BLOQUE_MANUAL = "Enviado a revisión a mano. Motivo: {motivo}."

AVISO_ASUMIR_REVISION = "Marca que asumes la revisión manual para aprobar."
AVISO_MOTIVO_OBLIGATORIO = "Indica el motivo para enviar a revisión."
AVISO_NADA_QUE_APROBAR = "Ninguno de los árboles elegidos está en revisión."
AVISO_NADA_QUE_ENVIAR = "Ninguno de los árboles elegidos está publicado."
AVISO_OMITIDOS_APROBAR = "{omitidos} árbol(es) omitido(s): ya estaban publicados."
AVISO_OMITIDOS_ENVIAR = "{omitidos} árbol(es) omitido(s): ya estaban en revisión."
AVISO_APROBADOS = "{total} árbol(es) aprobado(s) a mano y fuera de revisión."
AVISO_ENVIADOS = "{total} árbol(es) enviado(s) a revisión."
