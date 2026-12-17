# Censo arbóreo UPeU Lima — back

API del **Censo arbóreo UPeU Lima**, sistema web del censo de árboles del campus UPeU Ñaña con un mapa dividido en sectores. Este repo es el back: Django 5 + Django REST Framework + GeoDjango sobre PostgreSQL 16 + PostGIS 3.4, en Docker. Aquí vive el contrato `contrato/openapi.yaml`, que manda sobre el front.

## Levantar
Requiere Docker. En Git Bash, desde la raíz del repo:

```bash
cp .env.example .env          # y cambia las claves (POSTGRES_PASSWORD, DJANGO_SECRET_KEY)
docker compose up -d --build  # levanta la BD PostGIS (db) y la API Django (api)
```

Después abre `http://localhost:<API_PUERTO>/api/v1/salud` (el puerto está en tu `.env`). Con todo en orden responde `200` con `{"estado": "ok", ...}`.

Apagar: `docker compose down` (los datos se conservan; `-v` los borra).

## Rutas de la API
Todas cuelgan de `/api/v1/`, son de solo lectura (GET) y responden con la forma exacta de [`contrato/openapi.yaml`](contrato/openapi.yaml):

| Ruta | Qué devuelve |
|---|---|
| `GET /api/v1/salud` | Estado de la API y de la BD (`200` o `503`). |
| `GET /api/v1/sectores` | Los sectores como GeoJSON (polígonos en WGS84) con su `total_arboles`. |
| `GET /api/v1/sectores/{sector_id}/arboles` | Los árboles del sector como GeoJSON (puntos en WGS84), ordenados por `codigo`. |
| `GET /api/v1/arboles/{codigo}` | La cartilla completa de un árbol (por ejemplo `S01-A001`). |

Un sector o un árbol que no existe, o un código mal formado, da `404` con `{"detail": "No encontrado."}`. Todo error sale con ese formato, en español y sin trazas. Un POST, PUT, PATCH o DELETE se rechaza.

El admin de Django vive en `/<ADMIN_RUTA>` (de tu `.env`), no en `/admin/`.

## Variables de seguridad
Además de la BD y Django, el `.env` lleva (todas documentadas en [`.env.example`](.env.example)):
- `ADMIN_RUTA`: ruta del admin.
- `API_LIMITE_ANONIMO`: peticiones por IP que acepta la API (por ejemplo `120/min`); al pasarlo responde `429`.
- `ESRI_CLAVE` (opcional): clave de ArcGIS Location Platform para la capa satelital (Esri World Imagery) del mapa del panel. Sin ella el mapa usa OpenStreetMap. Es un secreto: vive solo en tu `.env`; restríngela por referrer a la URL del panel.
- `CORS_ORIGENES_PERMITIDOS` y `DJANGO_ALLOWED_HOSTS`: listas blancas del front y de los hosts.
- `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_HSTS_SECONDS`, `DJANGO_SESSION_COOKIE_SECURE` y `DJANGO_CSRF_COOKIE_SECURE`: apagados en desarrollo; en producción, HTTPS y cookies seguras.

## Cargar datos
Con los contenedores arriba, en Git Bash:

```bash
docker compose run --rm api python manage.py migrate
docker compose run --rm api python manage.py importar_sectores datos/sectores/sectores-utm18s-v1.geojson   # 5 sectores definitivos, 47,84 ha
docker compose run --rm api python manage.py cargar_demo datos/demo/arboles-demo-v1.json   # 73 árboles simulados (S2 a S5)
MSYS_NO_PATHCONV=1 docker compose run --rm -v /ruta/local/arb2-corregido.xlsx:/tmp/arb2-corregido.xlsx:ro   api python manage.py importar_planilla /tmp/arb2-corregido.xlsx --seco   # quita --seco para escribir
```

Cada árbol entra «publicado» o «en revisión» según la regla de calidad (ver abajo); el importador lista publicados, en revisión con sus motivos, duplicados no incorporados, ejemplos sin cambios y los textos de la planilla que no coinciden con una especie, un valor del catálogo, una brigada o un grupo. Los dos importadores se pueden repetir sin duplicar. La planilla de la brigada **no entra al repo**: se monta desde fuera, de solo lectura. Detalle y licencias en [datos/README.md](datos/README.md).

## Panel de administración
Mientras llega el panel propio (M2), el censo se administra en `/<ADMIN_RUTA>`. El panel usa [Unfold](https://github.com/unfoldadmin/django-unfold) con la paleta y la tipografía del sitio público: la configuración está en `config/unfold.py`, la hoja en `apps/censo/static/admin/censo/identidad.css` (un solo bloque `:root` con la paleta; el resto son variables) y el logo y el favicon en `static/admin/censo/marca/`. Las listas traen chips de color (estado del registro, de ejemplo, destacado), filtros, búsqueda y `PAGINA_ADMIN` filas por página. Un superusuario crea a cada persona desde «Usuarios», marca «Es staff» y la pone en un grupo:
- **Administrador:** todo sobre árboles y sectores (con su geometría), la papelera completa y la marca de ejemplo.
- **Editor:** crea y edita árboles, los ubica en el mapa, los manda a la papelera y los restaura; no elimina en definitiva, no edita sectores ni cambia la marca de ejemplo.

Nada se borra por error: «Eliminar» pide el motivo y manda el árbol a la **Papelera**, de donde se restaura (o, solo el Administrador, se elimina en definitiva). Cada cambio queda en el historial del registro, con quién, cuándo y qué cambió, y se puede volver a una versión anterior. No hay registro público.

**Calidad del registro:** un árbol vacío o inconsistente queda «en revisión»: no sale en la web, pero sí en el panel con sus motivos. El filtro «Estado del registro» de la lista de árboles los separa, la columna «Motivos de revisión» y el bloque de solo lectura del formulario dicen qué falta, y el índice avisa «N registros en revisión» con un enlace al filtro. El estado no se edita: lo recalcula la regla al guardar. Comandos (en Git Bash, con los contenedores arriba):
- `docker compose run --rm api python manage.py recalcular_calidad`: aplica la regla a todos los árboles (se corre tras `migrate` y cuando cambia el catálogo; se puede repetir).

**Cargar planilla:** Administrador y Editor (permiso `cargar_planilla`) suben el `.xlsx` de la brigada desde «Cargar planilla», en el índice del panel. Primero se valida sin guardar nada y se ve el resumen («N listos · N con campos vacíos · N inconsistentes · N duplicados»). Si hay registros inconsistentes o duplicados, una alerta pregunta si se quieren revisar: **Sí** abre una fila por registro, con el campo con problema resaltado y editable (listas con los valores activos del catálogo, números en campo numérico) y la casilla «Conservar» (desmarcada; de un código repetido se conserva solo uno); **No** avisa qué pasa con cada código y, al confirmar, incorpora solo los registros buenos. Lo conservado y completo se publica, lo conservado con problemas queda en revisión y el resultado lista los códigos de cada grupo. Solo `.xlsx` de hasta `TAMANO_MAXIMO_PLANILLA_BYTES` y `FILAS_MAXIMAS_PLANILLA` filas; el archivo no se guarda en el servidor y un lote sin decidir se descarta a las `HORAS_VIDA_LOTE_CARGA` horas. Solo quien subió el archivo puede confirmarlo. La consola (`importar_planilla`) usa los mismos pasos y no cambia.

**Mapa editable (ubicación de los árboles y fronteras de los sectores):** el mapa del formulario del árbol y del sector tiene un selector «Satélite | Calles» (el satélite solo con `ESRI_CLAVE`; la atribución de Esri y de sus proveedores, o la de OpenStreetMap, se ve sobre el mapa) y muestra de fondo, sin poder editarlos, los 5 sectores y los demás árboles.
- **Árbol:** un clic en «Agregar árbol» coloca el pin; en un árbol existente se arrastra. El formulario trae «UTM Este (m)» y «UTM Norte (m)» (zona 18S) editables y la latitud y la longitud de solo lectura: escribir las coordenadas mueve el pin y mover el pin las llena. Las coordenadas deben caer dentro del campus (la caja de los sectores más `MARGEN_CAMPUS_M`). Al cambiar la ubicación, el árbol queda con la marca «Ubicación corregida en el panel» (y su fecha), la regla de calidad se recalcula y el aviso dice en qué sector cae el punto. Editor y Administrador editan la ubicación; la casilla de la marca solo la edita el Administrador.
- **Gana el panel:** si la planilla (por consola o por «Cargar planilla») trae otra ubicación para un árbol con la marca, se conserva la del panel y el reporte avisa «Ubicación corregida en el panel; se mantiene». Con la misma ubicación no pasa nada.
- **Sector:** solo el Administrador mueve, agrega o quita vértices del polígono. Antes de guardar, si algún árbol quedaría a más de `TOLERANCIA_FUERA_DE_SECTOR_M` del polígono nuevo, el formulario cuenta cuántos y no guarda hasta pulsar «Guardar igual»; al guardar se recalcula la calidad de los árboles del sector y el panel avisa «N árboles quedaron fuera del sector y pasaron a revisión». Todo queda en el historial.
- **Planilla con coordenadas en grados:** en lugar de «UTM Este (m)» y «UTM Norte (m)» la planilla puede traer «Latitud» y «Longitud». Los grados WGS 84 del campus se convierten a UTM 18S; los valores de 6 y 7 cifras bajo esos encabezados se toman como UTM y el lote avisa «Columnas Latitud/Longitud con valores UTM: se tomaron como UTM»; otra cosa manda la fila a revisión con su motivo.

**Especies, brigadas y grupos:** Administrador y Editor agregan, editan y ven; solo el Administrador borra.
- **Especies:** nombre científico (único), nombre común, `alias` (otros nombres con que llega en la planilla, uno por línea), familia, forma, origen (el origen de un árbol es el de su especie) y la ficha de ayuda. Se filtran por «revisada» y por forma. Al editar un árbol, la especie se busca escribiendo (también por alias). La planilla nunca crea una especie: un nombre que no coincide deja el árbol en revisión y la especie nueva se crea aquí.
- **Brigadas:** una brigada con sus grupos (nombre, integrantes, alias) en la misma pantalla.
- **Planilla:** la columna «Grupo» es opcional. «Brigada» y «Grupo» se resuelven juntos (el grupo, por nombre o alias); un grupo o una brigada que no se reconocen no mandan el árbol a revisión: la consola los lista aparte y el texto queda en el árbol. Al corregir un registro con la especie no registrada, la pantalla de revisión ofrece las especies existentes.

**Cápsulas de ayuda (el «?» de la cartilla):** Administrador y Editor agregan, editan y ven, desde el panel, dos tablas (la ficha de cada especie se edita en «Especies»); solo el Administrador borra.
- **Ayudas de los datos:** qué es cada dato, en lenguaje simple; se pueden desactivar.
- **Catálogo de valores:** qué significa cada estado de las listas de la planilla. Cada fila muestra cuántos árboles vigentes tienen exactamente ese valor y se filtra por campo.
- **Ficha de la especie:** vive en la propia especie (sección «Ficha»); la fuente es obligatoria y solo salen en la API las **publicadas** (publicar es editar la especie).
- **Valores fuera del catálogo** (botón en el catálogo): los valores que usan los árboles y el catálogo no tiene, con su campo, cuántos árboles los usan y un enlace para agregarlos. Lo que la planilla trae con otras mayúsculas («bueno») ya se resuelve al valor del catálogo («Bueno»); la vista cuenta lo que no se pudo resolver (texto guardado en `valores_originales`), tal cual vino. Solo avisa: nunca cambia ni rechaza árboles.
- **Carga inicial:** `docker compose run --rm api python manage.py cargar_capsulas datos/capsulas/capsulas-v0.json [--actualizar]`. Sin `--actualizar` solo crea lo que falta y no pisa lo editado en el panel; con él sobrescribe los textos (conserva si una ficha está publicada y si una ayuda está activa). Valida el archivo entero antes de guardar.

**Placas QR:** quien puede ver los árboles tiene «Placas QR» en el índice del panel. Abre el generador de placas del sitio (`URL_SITIO`) con la misma sesión: el panel emite un token de administración y lo manda en el fragmento de la URL. Sin `URL_SITIO` la sección no aparece.

## Documentación
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): capas del back y quién llama a quién.
- [docs/requerimientos.md](docs/requerimientos.md): qué pide el stakeholder.
