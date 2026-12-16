# BE-admin-placas — Acceso de administración y listado de árboles para las placas QR

**Estado:** EN CURSO
**Presupuesto:** M
**Pasadas máx.:** 2
**Herramienta:** Claude Code (Risc117)
**Agente:** api-mvc
**Rama:** `ticket/BE-admin-placas`
**Canario:** jaspilita
**Issue:** #100

## Objetivo
Apoyar el generador de placas QR del front (PR #54 de frontend-MAN.OGG, ticket FE-admin-placas-qr), cuya ruta `/administracion/placas` hoy no tiene control de acceso: (1) un login de administración y una forma de saber si la sesión es de admin; (2) un listado, solo para admin, de los árboles de un sector y rango de «Código por ubicación», incluidos los que están en revisión o sin ubicar.

## Decisiones (16/12/2026, Risc117)
- **Login:** token firmado que vence, con las cuentas del panel; va en `Authorization: Bearer`. Sin cookies, sin dependencias ni migraciones.
- **Admin:** cuenta activa del panel con permiso de ver árboles (Administrador, Editor o superusuario).
- **Listado:** sin los árboles muertos ni los de la papelera; «estado» es el estado del registro (`publicado` / `en_revision`).
- **Contrato:** 0.11.0 en este mismo PR, en un commit propio anterior al del back.

## Archivos permitidos
- `contrato/openapi.yaml`, `contrato/README.md`
- `apps/core/sesion_admin.py`, `apps/core/api/{views,urls,serializers}.py`
- `apps/censo/api/{views,urls,serializers}.py`, `apps/censo/selectores/{__init__,placas}.py`
- `config/constantes/{general,permisos,seguridad}.py`
- `tests/core/test_sesion_admin.py`, `tests/censo/test_placas.py`
- `tests/censo/test_api_sin_campos_internos.py` (su test de «solo lecturas» admite el POST del login)
- `tests/core/test_contrato.py` (solo si fija la versión del contrato)
- `docs/{ARQUITECTURA,SEGURIDAD,ESTADO,CANARIOS}.md`, este ticket

## Criterios de aceptación
1. `POST /api/v1/admin/sesion` entrega un token solo a una cuenta de admin: 400 sin datos, 401 con credenciales malas, 403 sin acceso, 429 tras los intentos fallidos de `django-axes` (`tests/core/test_sesion_admin.py`).
2. `GET /api/v1/admin/sesion` responde `es_admin` sin fallar aunque no haya token o no valga; el token deja de valer al vencer, al cambiar la clave o al desactivar la cuenta (mismo archivo).
3. `GET /api/v1/admin/sectores/{sector_id}/arboles` da `codigo`, `nombre_comun`, `estado` y `sin_ubicacion`; con `desde` y `hasta` se limita al rango; 401 sin token, 403 sin permiso, 404 sin sector, 400 con un rango mal escrito (`tests/censo/test_placas.py`).
4. El resto de la API sigue siendo pública y de solo lectura.
5. `ruff check .`, `ruff format --check .`, `lint-imports`, `pytest --cov` y `scripts/validar_contrato.py` en verde.

## Resumen
(lo escribe el agente al terminar)
