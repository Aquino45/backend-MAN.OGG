# Arquitectura del back — Censo arbóreo UPeU Lima

Este archivo manda sobre dónde va cada cosa en el back. **Antes de crear un archivo, ubícalo aquí.** Si no encaja en ninguna capa, se detiene el trabajo y se pregunta; nunca inventa una carpeta nueva.

## 1. Idea en una línea
API REST (v1) de solo lectura para los datos del censo, en capas: **controlador delgado → servicio/selector → modelo**. Django + DRF + GeoDjango sobre PostGIS. El contrato `contrato/openapi.yaml` define la forma de cada respuesta. Es un **monolito modular**: un solo desplegable con fronteras internas que se verifican solas (§ 4 quater); el porqué está en [`decisiones/0001-monolito-modular.md`](decisiones/0001-monolito-modular.md).

## 2. Equivalencias con Spring (para quien viene de Java)
| Spring | Aquí | Archivo |
|---|---|---|
| `@Entity` (JPA) | modelo de Django | `apps/<dominio>/models/<tema>.py` |
| `JpaRepository` / consultas | **selector**: funciones de lectura con nombre, que devuelven QuerySets u objetos | `apps/<dominio>/selectores/<tema>.py` |
| `@Service` | **servicio**: escrituras y lógica (importar, transformar) | `apps/<dominio>/servicios/<accion>.py` |
| DTO + MapStruct | **serializer** de DRF (salida = forma del contrato; entrada = validación) | `apps/<dominio>/api/serializers.py` |
| `@RestController` | vista de DRF (`APIView` o función `@api_view`) | `apps/<dominio>/api/views.py` |
| `@RequestMapping` | rutas | `apps/<dominio>/api/urls.py` |
| `@ControllerAdvice` | manejador de errores de DRF | `apps/core/excepciones.py` |
| Spring Security | permisos, throttling y middlewares | `apps/core/seguridad.py` + `config/settings.py` |
| `application.properties` | `settings.py`, que lee el `.env` | `config/settings.py` + `.env.example` |
| constantes de negocio | un módulo por dominio | `config/constantes/<dominio>.py` |
| Flyway / Liquibase | migraciones | `apps/<dominio>/migrations/` |
| Swagger | contrato escrito primero | `contrato/openapi.yaml` |
| JUnit + MockMvc | pytest + `APIClient` | `tests/<dominio>/` |

## 3. Árbol
```text
backend/
├── config/                    ← transversal: settings, urls raíz, constantes
│   ├── settings.py            ← todo desde el entorno; nada de valores sueltos
│   ├── urls.py                ← monta cada app bajo PREFIJO_API; el admin bajo ADMIN_RUTA
│   └── constantes/            ← constantes de negocio, un módulo por dominio (MAYÚSCULAS, con docstring)
├── apps/
│   ├── core/                  ← lo técnico y compartido; no conoce al censo
│   │   ├── api/               ← views.py, urls.py, serializers.py (salud y sesión de admin)
│   │   ├── excepciones.py     ← formato único de errores
│   │   ├── seguridad.py       ← permisos y throttling por defecto
│   │   ├── sesion_admin.py    ← token de administración de la API: emitirlo, leerlo y exigirlo
│   │   ├── normalizacion.py   ← comparar textos (sin mayúsculas, tildes ni espacios de más); no toca la BD
│   │   └── migrations/        ← 0001_esquema (crea el esquema de la BD)
│   └── censo/                 ← el dominio del censo
│       ├── models/            ← un módulo por dominio; el __init__ reexporta los modelos
│       │   ├── campos.py      ← largos y campos comunes
│       │   ├── sector.py, arbol.py   ← Arbol, sus managers y la papelera
│       │   ├── catalogo.py    ← AyudaCampo, ValorCatalogo
│       │   ├── especies.py, brigadas.py
│       │   ├── carga.py       ← LoteCarga, FilaCarga
│       │   └── placas.py      ← PlacasQR, proxy sin tabla para la sección del panel
│       ├── selectores/        ← lecturas; el __init__ reexporta los nombres públicos
│       │   ├── arboles.py     ← publicados(), sectores_con_total(), conteos_por_sector_y_especie(), arboles_de_sector(id), arbol_por_codigo(cod), fotos_de_arboles()
│       │   ├── catalogo.py    ← conteos del catálogo para el panel
│       │   ├── textos.py      ← texto_de(arbol, campo), RELACIONES_DEL_ARBOL
│       │   ├── placas.py      ← arboles_para_placas(sector, códigos): solo admin, con los no publicados
│       │   └── capsulas.py    ← armar_capsulas(), buscar_ficha(): armado puro de lo leído
│       ├── servicios/         ← escrituras y lógica, un módulo por acción
│       │   ├── importar_sectores.py, importar_planilla.py
│       │   ├── lectura_planilla.py, conversiones_planilla.py   ← leer la hoja; convertir sus celdas
│       │   ├── carga_planilla.py, decisiones_planilla.py       ← evaluar; aplicar las decisiones
│       │   ├── lote_carga.py, resultados_carga.py              ← el lote del panel y sus reportes
│       │   ├── resolver_campos.py, validar_especie.py          ← del texto de la planilla a las tablas
│       │   ├── calidad_registro.py, papelera.py
│       │   ├── capsulas.py, historias_especies.py              ← cargar cápsulas e historias
│       │   ├── alias_especies.py, correccion_medidas.py, fotos_arboles.py
│       │   └── geometrias.py, mapa_del_panel.py, fronteras_del_sector.py
│       ├── api/
│       │   ├── serializers.py ← DTO de salida, con la forma exacta del contrato
│       │   ├── views.py       ← controladores delgados
│       │   └── urls.py
│       ├── admin/             ← el panel, un módulo por tema; el __init__ registra todo
│       │   ├── arboles.py, papelera.py, calidad.py, listas.py
│       │   ├── catalogos.py, capsulas.py                       ← especies, brigadas y sectores; cápsulas
│       │   ├── carga.py, carga_pantallas.py                    ← «Cargar planilla»
│       │   ├── placas.py      ← «Placas QR»: abre el generador del sitio con la sesión del panel
│       │   └── mapa.py, ubicacion.py, fronteras.py             ← mapa editable del árbol y del sector
│       ├── management/commands/ ← comandos delgados que llaman a un servicio
│       └── migrations/
├── contrato/                  ← openapi.yaml + ejemplos (manda)
├── datos/                     ← polígonos versionados; la planilla real NO entra
├── db/init/                   ← SQL del primer arranque de PostGIS
├── scripts/                   ← herramientas de CI (validar_contrato.py)
├── tests/                     ← espejo de apps/ (tests/core/, tests/censo/) y tests/arquitectura/, que verifica las reglas
└── docs/                      ← ARQUITECTURA (este), decisiones/ y requerimientos
```

## 4. Reglas de capas (quién puede llamar a quién)
El orden, de arriba hacia abajo: **`admin`, `api` y `management` → `servicios` → `selectores` → `models`**. Cada capa usa las de abajo y **nadie importa hacia arriba**. `admin`, `api` y `management` tampoco se importan entre sí.

| Capa | Puede usar | No puede |
|---|---|---|
| `api/views.py` (controlador) | selectores, servicios, serializers, permisos | tocar el ORM directo, tener lógica de negocio, armar JSON a mano |
| `api/serializers.py` (DTO) | modelos (para leer campos) | consultar la BD, llamar servicios ni selectores |
| `admin/` (panel) | servicios, selectores, modelos | importar de `api`, tener lógica de negocio (va en un servicio) |
| `management/commands/` | servicios | tener lógica (solo argumentos → servicio → imprimir el reporte), importar modelos o selectores directo |
| `servicios/` (escritura y lógica) | selectores, modelos, constantes | saber de HTTP (`request`, `Response`) ni imprimir; devuelven datos o un reporte |
| `selectores/` (lectura) | modelos y el ORM | escribir en la BD, saber de HTTP, importar servicios |
| `models/` | constantes | importar capas de arriba |
| `apps/core/` | Django y DRF | importar de `apps.censo` |
| `config/constantes/` | otras constantes | importar de `apps` |

- Toda coordenada se guarda en `SRID_UTM_CENSO` y se transforma a `SRID_MAPA` en el **selector**, con PostGIS (`Transform`), nunca a mano.
- Lo que el selector necesita para armar una lectura (por ejemplo las cápsulas de la cartilla) es lectura pura y vive en `selectores/`; un servicio lo puede usar, nunca al revés.
- Un archivo de más de 300 líneas se parte **por responsabilidad**, y cada pieza nueva viene con su test. Las migraciones y los tests no cuentan.
- Un paquete (`models/`, `selectores/`) reexporta sus nombres públicos en el `__init__.py`; las constantes no (§ 4 ter). Un nombre que usa otro módulo no empieza con `_`.

## 4 bis. Modelo de datos de los catálogos
`Arbol` ya no es una tabla plana: lo que es de la especie, del catálogo o de la brigada vive en su tabla y el árbol lo referencia. **La API no cambia**: los serializers aplanan las tablas, así que el contrato sigue igual.

| Tabla | Qué guarda | Relación |
|---|---|---|
| `Especie` (con historial) | nombre científico (único), nombre común, `alias` (uno por línea), familia, `forma`, densidad de la madera, la ficha de ayuda (`beneficios`, `dato_curioso`, `cuidados`, `fuente_ficha`, `ficha_publicada`) y `revisada` | `origen` → `ValorCatalogo` (campo `origen`) |
| `Brigada` (con historial) | `nombre` (único), `activa` | tiene muchos `GrupoBrigada` |
| `GrupoBrigada` (con historial) | `nombre` (único dentro de la brigada), `integrantes`, `alias`, `activo` | `brigada` → `Brigada` |
| `Arbol` | `especie`, `grupo`, los 8 estados (`tipo_individuo`, `identificacion`, `condicion_conservacion`, `estado_general`, `estado_copa`, `tronco_danos`, `raices_base`, `interferencia_entorno`) como FK a `ValorCatalogo`, y `valores_originales` (JSON) | todas opcionales; la brigada del árbol sale de su grupo |

- **Nunca se inventa una especie en la ingesta.** `servicios/resolver_campos.py` busca el texto de la planilla (normalizado: sin mayúsculas, tildes ni espacios de más) en el nombre científico, el alias y el nombre común. Lo que no coincide con una sola fila queda en `valores_originales` y el árbol va a revisión (especie y estados). El **grupo es opcional**: «Brigada» y «Grupo» se resuelven juntos y lo que no se reconoce solo se informa.
- `texto_de(arbol, campo)` (`selectores/textos.py`) devuelve el texto de un dato desde las tablas y, si falta, desde `valores_originales`; lo usan la regla de calidad y las cápsulas; el serializer hace el mismo aplanado leyendo los campos que trae el selector (no llama servicios ni selectores).
- Los nombres de una especie no pueden chocar con los de otra: `servicios/validar_especie.py` lo valida (lo llaman el formulario del panel, `cargar_capsulas` y `cargar_historias_especies`; los modelos no importan servicios).
- La historia, los datos curiosos y las fuentes de una especie se cargan con `servicios/historias_especies.py` (comando `cargar_historias_especies`, datos en `datos/especies/`). `confianza_ficha`, `notas_revision` y `publicacion_provisional` son internos: nunca salen por la API.
- Una especie con `revisada = false` nació de un nombre que nadie ha confirmado; se revisa en el panel.

## 4 ter. Constantes por dominio
**Una constante vive en el módulo de su dominio; el `__init__.py` no reexporta nada.** Se importa siempre del módulo (`from config.constantes.calidad import ESTADO_REGISTRO_PUBLICADO`). Un módulo solo depende de los de abajo (`panel` → `calidad`, `carga`; nada importa hacia `panel`) y no hay ciclos.

| Módulo | Qué guarda |
|---|---|
| `general.py` | prefijo de la API, SRID, decimales, unidades, patrón del código, largo de texto |
| `permisos.py` | nombres de rol, permisos propios y permisos de cada rol |
| `planilla.py` | hoja, columnas, formatos y coordenadas de la planilla de la brigada |
| `carga.py` | cargar la planilla desde el panel: límites, estados del lote, decisiones, textos y mensajes |
| `calidad.py` | estado del registro, obligatorios, rangos de medidas, motivos de revisión y CO₂ simulado |
| `catalogos.py` | especies, brigadas, formas, ayudas y cápsulas del panel |
| `geometrias.py` | rangos y márgenes del campus, ubicación de los árboles, fronteras de los sectores |
| `mapa.py` | mapa editable del panel: mosaicos, capas, estilos, textos y campos de ubicación |
| `panel.py` | identidad y listas del panel: títulos, logo, chips, columnas, filtros y avisos |

- Los rangos del campus viven solo en `geometrias.py`; la comparación (`en_rango`) está una vez, en `servicios/geometrias.py`.

## 4 quater. Cómo se verifican las reglas
Nada de esto depende de la memoria de nadie: si una regla se rompe, el CI falla.

| Regla | Quién la verifica | Cómo se corre |
|---|---|---|
| Capas (§ 4) | `import-linter`, con los contratos de `pyproject.toml` (`[tool.importlinter]`) | `docker compose run --rm --no-deps api lint-imports` (job `lint` del CI) y `tests/arquitectura/test_capas.py` |
| Tope de 300 líneas | `tests/arquitectura/test_tamano_de_archivos.py`, con sus excepciones y la razón de cada una | `docker compose run --rm --no-deps api pytest tests/arquitectura` |
| Sin migraciones pendientes | Django | `docker compose run --rm --no-deps api python manage.py makemigrations --check --dry-run` |
| Forma de las respuestas | el contrato | `scripts/validar_contrato.py` y los tests de serializers |

- **Una capa o un paquete nuevo** se suma primero aquí y, en el mismo cambio, al contrato `layers` de `pyproject.toml`.
- **Una excepción al tope** se escribe en el test con su razón; la lista se achica, no se agranda.

## 5. Receta: agregar un endpoint
1. ¿Está en el contrato? Si no, primero se cambia el contrato, y lo aprueba quien lleva el front.
2. **Selector** en `selectores/<tema>.py` (y su nombre en el `__init__.py`), con su test en `tests/<dominio>/test_selectores.py`.
3. **Serializer** en `api/serializers.py` con la forma exacta del schema del contrato. Su test valida la salida contra el schema con `jsonschema`, igual que `scripts/validar_contrato.py`.
4. **Vista** en `api/views.py`: solo GET, valida el parámetro de ruta (por ejemplo el `codigo` con `PATRON_CODIGO_ARBOL`), llama al selector y devuelve el serializer. Un 404 sale de una excepción, que transforma `apps/core/excepciones.py`.
5. **Ruta** en `api/urls.py`, incluida desde `config/urls.py`.
6. **Test de API** con `APIClient`: 200 con la forma del contrato y 404 con `{"detail": …}`.

## 6. Seguridad mínima
- **API de solo lectura por defecto:** `DEFAULT_PERMISSION_CLASSES` solo permite métodos seguros (GET, HEAD, OPTIONS), aunque una vista se olvide de declararlo.
- **Administración (`/api/v1/admin/…`):** las cuentas del panel entran en `POST /admin/sesion` y reciben un token firmado que vence (`apps/core/sesion_admin.py`); las rutas de admin usan `AutenticacionPorToken` y `SoloAdmin`. Ese `POST` es el único de la API.
- **Throttling** para anónimos, con la tasa en `.env` (`API_LIMITE_ANONIMO`, por ejemplo `120/min`).
- **Errores:** un formato único `{"detail": "…"}` en español; nunca trazas. En producción, `DEBUG=false`.
- **Producción, desde `.env`:** `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` y `CSRF_TRUSTED_ORIGINS`.
- **CORS** con lista blanca (`CORS_ORIGENES_PERMITIDOS`) y **`ALLOWED_HOSTS`** desde `.env`.
- **Admin:** con el login propio de Django, ruta configurable (`ADMIN_RUTA`, no `admin/` fijo) y middlewares de sesión, CSRF y clickjacking activos.
- **Entradas:** todo parámetro de ruta se valida con su patrón antes de tocar la BD.
- Secretos solo en `.env`; el repo es público.

## 7. Nombres
- Python en `snake_case` y en español; constantes en `MAYÚSCULAS`.
- Los campos se llaman igual que en el contrato y llevan la unidad (`dap_cm`, `altura_total_m`).
- Selectores con nombre de lo que devuelven (`arboles_de_sector`); servicios con verbo (`importar_planilla`).
