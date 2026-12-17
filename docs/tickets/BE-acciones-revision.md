# BE-acciones-revision — Aprobar o enviar a revisión desde el panel

**Estado:** EN REVISIÓN
**Presupuesto:** M
**Pasadas máx.:** 2
**Herramienta:** Claude Code (Risc117)
**Agente:** ORQ-RISC
**Rama:** `ticket/BE-acciones-revision`
**Canario:** gipsita
**Issue:** #111

## Objetivo
En Árboles, los árboles en revisión solo tienen la acción «mandar a la papelera». Se agregan «Aprobar y sacar de revisión» (con confirmación) y «Enviar a revisión» (con motivo manual), con constancia en el historial, y una aprobación manual no se pisa mientras los datos no cambien.

## Archivos permitidos
- `apps/censo/models/arbol.py`, `apps/censo/migrations/0021_aprobacion_manual_de_la_revision.py`
- `apps/censo/servicios/huella_registro.py`, `aprobacion_manual.py` (nuevos), `calidad_registro.py`, `carga_planilla.py`, `decisiones_planilla.py`
- `apps/censo/admin/acciones_revision.py` (nuevo), `arboles.py`, `calidad.py`
- `apps/censo/templates/admin/censo/arbol/confirmar_revision_manual.html` (nuevo)
- `config/constantes/revision_manual.py` (nuevo)
- `tests/censo/test_aprobacion_manual.py` (nuevo), `docs/tickets/BE-acciones-revision.md`, `docs/CANARIOS.md`

## Criterios de aceptación
1. «Aprobar» publica los elegidos (también con «seleccionar todos los N resultados»), tras una confirmación que muestra cuántos son y cuántos tienen motivos activos, y exige marcar que se asume la revisión manual.
2. «Enviar a revisión» pide un motivo y deja al árbol en revisión con él.
3. El historial dice quién aprobó, cuándo y qué motivos tenía; los motivos no se pierden.
4. Una nueva carga de planilla o `recalcular_calidad` no revierte la aprobación si los datos no cambiaron.
5. Solo quien puede cambiar árboles usa las acciones. El contrato público no cambia.

## Resumen
- Acciones «Aprobar y sacar de revisión» (solo en revisión; confirmación con conteos y casilla) y «Enviar a revisión» (solo publicados; motivo obligatorio), con permiso de cambiar árboles y «seleccionar todos los N resultados».
- Constancia: `aprobado_en`, `aprobado_por`, `motivos_aprobados` (los motivos pasan ahí y `motivos_revision` queda vacío) e historial con usuario y motivo; bloque en el formulario del árbol.
- La regla respeta la aprobación mientras la huella de los datos coincida (`huella_registro.py`): `recalcular_calidad` y las dos cargas de planilla no la pisan; un dato distinto la descarta. Lo enviado a mano se queda en revisión hasta aprobarlo.
- Migración 0021 (solo esquema) aplicada en la base de Docker con respaldo previo (`censo-antes-de-aprobacion-manual-20261217.dump`); ningún árbol cambia de estado.
- Tests: 19 nuevos; `pytest` 1230 passed, `ruff`, `lint-imports` y migraciones al día. Contrato sin cambios.
- Hice fuera de lo pedido: nada.
- Zapatito roto · BE-acciones-revision · gipsita
