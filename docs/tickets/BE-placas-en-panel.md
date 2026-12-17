# BE-placas-en-panel — «Placas QR» en el panel del censo

**Estado:** EN REVISIÓN
**Presupuesto:** S
**Pasadas máx.:** 2
**Herramienta:** Claude Code (Risc117)
**Agente:** principal
**Rama:** `ticket/BE-placas-en-panel` (desde `ticket/BE-admin-placas`, PR #101)
**Canario:** antracita
**Issue:** #104

## Objetivo
Que «Placas QR» sea una sección más del panel, junto a «Cargar planilla», y que abra el generador del front (frontend-MAN.OGG#61) con la sesión que ya se tiene en el panel, sin un segundo login.

## Decisiones (16/12/2026, Risc117)
- El panel emite el token de `apps/core/sesion_admin.py` y redirige a `URL_SITIO` + `/administracion/placas` con el token en el fragmento de la URL.
- La sección es un modelo proxy sin tabla ni permisos propios: la ve quien cumple `es_admin`.
- Sin `URL_SITIO`, la sección no aparece.

## Archivos permitidos
- `apps/censo/models/{__init__,placas}.py`, `apps/censo/admin/{__init__,placas}.py`
- `apps/censo/migrations/0021_placas_qr.py`
- `config/settings.py`, `config/constantes/panel.py`
- `.env.example`, `render.yaml`
- `tests/censo/test_placas_panel.py`
- `tests/censo/test_panel_identidad.py` (su recorrido de listas salta «Placas QR», que no tiene lista)
- `README.md`, `docs/{ARQUITECTURA,SEGURIDAD,ESTADO,CANARIOS}.md`, este ticket

## Criterios de aceptación
1. Una cuenta de admin ve «Placas QR» en el índice del panel; sin permiso de ver árboles o sin `URL_SITIO`, no (`tests/censo/test_placas_panel.py`).
2. Entrar redirige a `URL_SITIO/administracion/placas#token=…&expira_en=…&usuario=…`, con un token que abre el listado de admin (mismo archivo).
3. Sin sesión pide el login del panel; sin permiso, 403; la respuesta no se guarda en caché (mismo archivo).
4. No hay tabla ni columna nueva.
5. `ruff check .`, `ruff format --check .`, `lint-imports`, `pytest --cov` y `scripts/validar_contrato.py` en verde.

## Resumen
- Sección «Placas QR» en el panel (`apps/censo/admin/placas.py`), proxy sin tabla (`migrations/0021_placas_qr.py`) y `URL_SITIO` opcional.
- `pytest --cov`: 1220 pasan, 7 saltados, 3 xfail, 97,33 %. `ruff check`, `ruff format --check`, `lint-imports` (5/5) y `validar_contrato.py` en verde.
- Tras esa corrida solo cambió el orden de un import en un test; `ruff` y los 27 tests de los dos archivos afectados, repetidos.
- No se probó a mano en el navegador ni se aplicó la `0021` a una base real (sin verificar).
- Hice fuera de lo pedido: `test_panel_identidad.py` salta «Placas QR» en su recorrido de listas, y la sección fija `list_per_page` porque el panel lo pide a todas.
- Consumo: 1 pasada.
- Zapatito roto · BE-placas-en-panel · antracita
