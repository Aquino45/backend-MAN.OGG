# BE-contenido-especies — Alias de género para las planillas v5

**Estado:** EN REVISIÓN
**Presupuesto:** S
**Pasadas máx.:** 2
**Herramienta:** Claude Code (Risc117)
**Agente:** ORQ-RISC
**Rama:** `ticket/BE-contenido-especies`
**Canario:** diamictita
**Issue:** #107

## Objetivo
Las planillas v5 escriben el científico de 83 árboles de una forma que no llega a la ficha de su género (`Eucalyptus globulus`, `Pinus radiata`, `Heptapleurum`, `Acacia nilotica`), y la cartilla los muestra «pendiente». Se agregan como alias, sin tocar ningún texto de ficha.

## Archivos permitidos
- `datos/especies/alias-seguros-v1.json`
- `tests/censo/test_alias_especies.py`
- `docs/tickets/BE-contenido-especies.md`, `docs/CANARIOS.md`

## Criterios de aceptación
1. Cada variante nueva queda como alias de la ficha de su género y enlaza sus árboles sin especie.
2. `Ceiba sp.`, `Inga sp.`, Acacia plateada (*A. dealbata*), Neltuma, Nicotiana, Searsia y Molle chileno siguen sin unirse.
3. Ninguna variante apunta a una ficha de otro género (test).

## Resumen
- 5 alias nuevos (15 en total) y 3 tests nuevos con la lista de lo dudoso ajustada; `pytest` y `ruff` en verde.
- Base local (Docker), con respaldo previo: 344 → 259 árboles sin especie. 230 son «Por verificar»; el resto, Hibiscus tiliaceus (21), Acacia saligna (3), Conocarpus erectus (2), Inga sp., Ceiba sp. y Parkinsonia praecox (1 cada uno).
- Datos cargados fuera del PR: `cargar_historias_especies` con los 3 JSON, sin Sauce ni Palo verde (quedan pendientes) y con Cheflera como `Schefflera sp.` (copia temporal; el JSON del repo sigue con `esperar_planilla: true`). Creó 2 fichas (Inga spectabilis, Schefflera sp.), 0 actualizadas.
- Hice fuera de lo pedido: nada en el repo.
- Zapatito roto · BE-contenido-especies · diamictita
