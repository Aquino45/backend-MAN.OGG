# BE-muertos-no-en-revision — Un árbol muerto con datos válidos se publica

**Estado:** EN REVISIÓN
**Presupuesto:** M
**Pasadas máx.:** 2
**Herramienta:** Claude Code (Risc117)
**Agente:** ORQ-RISC
**Rama:** `ticket/BE-muertos-no-en-revision`
**Canario:** argilita
**Issue:** #109

## Objetivo
Hoy los 331 árboles muertos quedan en `en_revision` con el motivo «Árbol muerto» aunque sus datos estén bien (225 tienen solo ese motivo). «Árbol muerto» deja de ser un motivo de revisión por sí solo: un muerto con datos válidos se publica y se muestra como muerto; los demás motivos (duplicado, fuera del sector, datos faltantes o inválidos, sin ubicación) siguen mandando a revisión.

## Archivos permitidos
- `apps/censo/servicios/calidad_registro.py`, `apps/censo/servicios/carga_planilla.py`, `config/constantes/calidad.py`
- `apps/censo/selectores/arboles.py` (los muertos no salen en la API pública)
- `apps/censo/management/commands/publicar_muertos.py` y `apps/censo/servicios/publicar_muertos.py` (nuevos)
- `tests/censo/test_conteos.py`, `tests/censo/test_planilla_opcionales_y_muertos.py`, `tests/censo/test_muertos_publicados.py` (nuevo)
- `docs/tickets/BE-muertos-no-en-revision.md`, `docs/CANARIOS.md`

## Criterios de aceptación
1. Un árbol muerto sin otros motivos queda `publicado`; con otro motivo, `en_revision` y sin la línea «Árbol muerto».
2. El comando `--seco` cuenta sin guardar; sin `--seco` publica solo los de motivo único «Árbol muerto», es repetible y no toca a los demás.
3. `/conteos` no cambia sus cifras (un muerto sigue contando solo como muerto).
4. Un muerto publicado no sale en `/sectores/{id}/arboles`, ni en `total_arboles`, ni tiene cartilla (404): el contrato 0.11.0 no cambia.

## Resumen
- `evaluar()` ya no pone «Árbol muerto» (constante y filtro de `_clasificar` fuera); `publicados()` y `sectores_con_total()` suman `es_muerto=False`. `publicar_muertos [--seco]`, idempotente, sin `recalcular_calidad`.
- Base de Docker, con respaldo previo (`censo-antes-de-muertos-20261217.dump`): 225 publicados y 106 con la línea quitada (siguen en revisión); en revisión 372 → 147 (41 vivos + 106 muertos con otro motivo); repetirlo da 0.
- `/conteos`, `total_arboles`, `/sectores/N/arboles` y cartilla: idénticos antes y después (vivos_publicados 1271, muertos 331, en_revision 41).
- Tests: 17 nuevos o ajustados; `pytest` 1220 passed, `ruff` y el contrato en verde.
- Hice fuera de lo pedido: nada.
- Zapatito roto · BE-muertos-no-en-revision · argilita
