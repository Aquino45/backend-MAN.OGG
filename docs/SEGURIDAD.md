# Seguridad del back — qué se protege, de qué y cómo

Este documento es el plan de seguridad del back. Dice qué hay que cuidar, qué controles existen, qué faltaba y qué se deja para después, con su razón. Se revisa cada vez que cambia la superficie del sistema: una ruta nueva, un rol nuevo o una dependencia nueva.

Fuentes: [OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/editions/2023/en/0x11-t10/) y la [lista de despliegue de Django 5.2](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

## 1. Qué se protege
| Qué | Por qué importa | Dónde vive |
|---|---|---|
| Los datos del censo (árboles, sectores, especies, historial) | Son el producto. Un dato borrado o cambiado sin rastro le quita valor a todo el censo | PostgreSQL + PostGIS |
| Las cuentas del panel (Administrador y Editor) | Con una cuenta se puede cambiar o mandar a la papelera cualquier árbol | Usuarios de Django, contraseñas con Argon2 |
| Los secretos (`DJANGO_SECRET_KEY`, clave de la base, `ESRI_CLAVE`) | Con la clave secreta se falsifican sesiones; con la de la base se salta todo lo demás | Solo en el `.env` de cada entorno; nunca en git |
| La disponibilidad de la API pública | El mapa del sitio depende de ella | API de solo lectura |
| Los respaldos | Traen todos los datos, también las cuentas | Fuera del repo; cifrados si salen de la PC (`docs/OPERACION.md` § 6) |

**Quién usa qué.** El público lee la API sin identificarse. El panel lo usan pocas personas con cuenta, que además pueden entrar por la API (§ 5 bis) para generar las placas. No hay API de escritura de datos ni registro de usuarios.

## 2. Amenazas contra el OWASP API Security Top 10 (2023)
«Este ticket» es BE-030. «M2» es trabajo que queda escrito para después, con su razón.

| # | Riesgo (OWASP 2023) | Qué significa aquí | Control que ya existía | Brecha | Acción |
|---|---|---|---|---|---|
| API1 | Autorización rota a nivel de objeto | Pedir por la API un árbol que no debería verse (en la papelera o en revisión) | Toda lectura pública parte de `selectores.publicados()`: solo vigentes y publicados; lo demás da 404 | Ninguna en la v1: no hay objetos «de alguien» | **Este ticket:** `tests/censo/test_api_sin_campos_internos.py` arma un árbol publicado, uno en revisión y uno en la papelera y comprueba que la lista solo trae el publicado; los casos de uso CU-03 y CU-05 lo recorren por el panel. **M2:** permisos por objeto cuando exista la API de escritura |
| API2 | Autenticación rota | Adivinar la contraseña del panel probando muchas veces; robar una sesión | Acceso de Django con CSRF, validadores de contraseña, cookies seguras por `.env` | Sin bloqueo por intentos; PBKDF2 por defecto; la sesión no vencía por inactividad; sin registro de accesos | **Este ticket:** bloqueo temporal con `django-axes`, Argon2, mínimo de 12 caracteres, vencimiento por inactividad y registro de ingresos correctos y fallidos. **M2:** segundo factor (§ 6) |
| API3 | Autorización rota a nivel de propiedad | Que la API entregue campos internos (el `id` numérico, quién borró, el usuario del historial) | Los serializers arman la salida campo por campo según el contrato; se publica el `uid`, no el `id` | No había un test que lo impidiera para siempre | **Este ticket:** un test compara cada respuesta con el contrato y con una lista de nombres internos que nunca deben salir |
| API4 | Consumo de recursos sin límite | Tumbar la API a fuerza de pedidos; subir un archivo enorme o una «bomba» comprimida | Límite de pedidos para anónimos; tamaño y filas máximos de la planilla | Un solo límite para todo; el archivo se abría sin mirar antes qué era | **Este ticket:** límite por tipo de ruta (`API_LIMITE_LISTA` y `API_LIMITE_DETALLE`; si no se definen valen lo mismo que `API_LIMITE_ANONIMO`), comprobación de que el archivo es un Excel de verdad y de su tamaño al descomprimir, antes de abrirlo. **M2:** paginación de las listas (hoy van enteras por sector: lo fija el contrato) |
| API5 | Autorización rota a nivel de función | Que un Editor haga lo que solo hace un Administrador; que alguien escriba por la API | La API es de solo lectura por defecto; roles por grupos y permisos; solo el Administrador elimina en definitiva | La API respondía 403 a una escritura, que suena a «te falta permiso» | **Este ticket:** responde 405 (ese método no existe). Los casos de uso de accesos ya cubren los roles |
| API6 | Acceso sin límite a flujos sensibles | Automatizar la carga de planillas o el acceso al panel | La carga pide sesión y el permiso `cargar_planilla`; cada lote queda a nombre de quien lo subió | Sin freno a los intentos de acceso | **Este ticket:** el bloqueo de API2 |
| API7 | Falsificación de pedidos del lado del servidor (SSRF) | Hacer que el servidor pida una dirección que le pasa el usuario | El back no pide ninguna dirección que venga del usuario: los mosaicos del mapa los pide el navegador | Ninguna | **Este ticket:** queda escrito como regla: si algún día el back descarga algo por una dirección de usuario, va con lista blanca |
| API8 | Configuración insegura | Salir a producción con `DEBUG`, sin HTTPS o con cabeceras de menos | `SECURE_*` y cookies por `.env`; errores sin trazas; CORS con lista blanca; panel en `ADMIN_RUTA` | Nada verificaba la configuración de producción; sin política de contenido (CSP) | **Este ticket:** `check --deploy --fail-level WARNING` limpio y verificado en el CI; HSTS completo; CSP en modo «solo informar» |
| API9 | Inventario mal llevado | Rutas viejas u olvidadas, versiones sin dueño | Una sola versión (`/api/v1/`), 4 rutas, todas en `contrato/openapi.yaml`, validado en el CI | Dependencias sin revisar | **Este ticket:** `pip-audit` en el CI y Dependabot semanal; un test comprueba que las rutas de la API son las del contrato |
| API10 | Consumo inseguro de otras API | Confiar a ciegas en lo que responde un tercero | El back no consume ninguna API externa | Ninguna | **M2**, si se suma una (por ejemplo un geocodificador): validar lo que responde como si viniera de un usuario |

## 3. Lista de despliegue de Django
`python manage.py check --deploy --fail-level WARNING` debe salir limpio con los valores de producción. Lo comprueba `tests/core/test_despliegue.py` en cada corrida del CI.

| Ajuste | En producción | De dónde sale |
|---|---|---|
| `DEBUG` | apagado | `DJANGO_DEBUG=false` |
| `SECRET_KEY` | larga, única y sin valor por defecto | `DJANGO_SECRET_KEY` |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, CORS | solo los dominios propios | `.env` |
| HTTPS obligatorio | sí | `DJANGO_SECURE_SSL_REDIRECT=true` |
| HSTS | un año, con subdominios y precarga | `DJANGO_SECURE_HSTS_SECONDS` y sus dos compañeros |
| Cookies de sesión y CSRF | solo por HTTPS | `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE` |
| Cabeceras | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, COOP | valores por defecto de Django y `DJANGO_REFERRER_POLICY` |
| Política de contenido (CSP) | «solo informar»; obligatoria con `DJANGO_CSP_OBLIGATORIA=true` | `config/settings.py`, con los orígenes de los mosaicos de `config/constantes/mapa.py` |
| Ruta del panel | una propia; nunca `admin/` | `ADMIN_RUTA` (un chequeo propio avisa si es `admin/`) |

**Por qué la CSP entra en «solo informar».** El panel carga el mapa (OpenLayers desde su CDN y mosaicos de OpenStreetMap y Esri) y la plantilla del panel usa estilos y scripts en línea. Una política estricta desde el primer día lo rompería. En «solo informar» el navegador avisa en su consola qué se habría bloqueado y no bloquea nada. Con esos avisos se ajusta la lista y recién entonces se pasa a obligatoria.

La política de hoy deja pasar lo propio, el CDN de OpenLayers y los dos servidores de mosaicos. Lleva dos permisos amplios, a propósito: `'unsafe-inline'` (la plantilla del mapa trae scripts y estilos en línea) y `'unsafe-eval'` (el panel, Unfold, usa Alpine.js, que evalúa expresiones). Con ella, el acceso, el índice y el formulario de un árbol con su mapa no dejan ningún aviso en la consola del navegador (probado el 28/11/2026 sobre una base de prueba). Quitar esos dos permisos pide marcar cada script con un `nonce`: queda para M2.

## 4. Cifrado
- **En tránsito:** HTTPS obligatorio en producción (redirección y HSTS). El certificado lo pone la plataforma donde se publique.
- **En reposo:** las contraseñas se guardan con Argon2 (las que ya existían con PBKDF2 se actualizan solas la próxima vez que esa persona entre). El disco de la base lo cifra la plataforma. Un respaldo que sale de la PC se cifra antes (`docs/OPERACION.md` § 6).
- **Lo que no se cifra y por qué:** los datos del censo son públicos por diseño; cifrar columnas no protege nada y complica las consultas espaciales.

## 5. Tokens: diseño para cuando exista la API de escritura (no implementado)
Hoy no hay quién use un token: la API pública no se identifica y el panel usa la sesión de Django con CSRF. Implementarlos ahora sería sumar superficie de ataque sin uso. Cuando exista una API de escritura (por ejemplo, un panel propio en React):

1. **Token de acceso corto** (unos minutos), firmado, que el front guarda solo en memoria y manda en la cabecera `Authorization`.
2. **Token de renovación rotativo** en una cookie `HttpOnly`, `Secure` y `SameSite=Strict`, limitada a la ruta de renovación. Cada uso entrega uno nuevo y anula el anterior.
3. **Lista de revocados:** si llega un token de renovación ya usado, se asume robo y se anula toda esa familia de tokens. Cerrar sesión revoca.
4. **Permisos por rol** en cada vista de escritura (los mismos grupos Administrador y Editor), más límites de pedidos por usuario.
5. Antes de escribir código: un ticket de contrato que describa las rutas de acceso y sus errores (401 y 403), y los casos de uso de accesos ampliados.

## 5 bis. Acceso de administración por la API (BE-admin-placas)
Para el generador de placas del front hay un acceso más simple que el del § 5, porque solo sirve para **leer** (`codigo`, nombre común y estado, también de árboles no publicados):

- `POST /api/v1/admin/sesion` usa las cuentas del panel, con el mismo bloqueo de `django-axes` (usuario + IP), el mismo registro de accesos y el límite de pedidos para anónimos.
- El token va firmado con `SECRET_KEY`, vale `MINUTOS_DE_SESION_DE_ADMIN_API` y viaja en `Authorization: Bearer`; no hay cookies, así que no aplica CSRF. Las respuestas llevan `no-store`.
- Deja de valer al vencer, al cambiar la clave, al desactivar la cuenta o al quitarle el panel o el permiso.
- **Lo que no hace:** no se puede revocar un token suelto (cerrar sesión es descartarlo) y no hay renovación. Antes de que la API escriba datos, se implementa el § 5.
- En producción exige HTTPS, como el panel.

**Desde el panel (BE-placas-en-panel):** «Placas QR» emite el mismo token a quien ya tiene sesión en el panel y redirige a `URL_SITIO` con el token en el fragmento de la URL, que el navegador no manda a ningún servidor. El front lo borra de la barra al leerlo y lo guarda en `sessionStorage`. Cerrar la sesión del panel no anula un token ya entregado: deja de valer al vencer, al cambiar la clave o al perder el acceso. `URL_SITIO` debe ser https en producción: es quien recibe el token.

## 6. Segundo factor para el panel (propuesta, no implementado)
Un código de un solo uso (TOTP, con una aplicación de autenticación) después de la contraseña, obligatorio para el Administrador y opcional para el Editor, con códigos de respaldo impresos. Queda para M2: necesita decidir cómo se recupera una cuenta que perdió su teléfono, y eso es una decisión de operación, no de código.

## 7. Qué queda para M2
| Tema | Razón |
|---|---|
| Tokens y API de escritura (§ 5) | No hay consumidor todavía |
| Segundo factor (§ 6) | Falta definir la recuperación de cuentas |
| CSP obligatoria y un lugar donde recibir sus avisos | Primero hay que juntar los avisos del modo «solo informar» con el panel publicado |
| Paginación de las listas de la API | Cambia el contrato: necesita su ticket de contrato |
| Tope de destacados con bloqueo en la base | Dos personas a la vez pueden pasarse del tope; ya estaba anotado en `docs/ESTADO.md` |
| Rotación periódica de la clave secreta y de la clave de la base | Depende de dónde se publique |
| Quién puede leer el registro de accesos | El registro anota el usuario que se escribió (recortado y sin saltos de línea). Si alguien escribe su contraseña en el campo de usuario, queda ahí: el registro se trata como dato sensible y se define quién lo lee al publicar |
| Detrás del proxy de la plataforma: `SECURE_PROXY_SSL_HEADER` y `PANEL_PROXIES_DELANTE` | Depende de dónde se publique; va con el ticket de despliegue. Sin eso, el bloqueo ve la IP del proxy y no la de la persona |
| `'unsafe-inline'` y `'unsafe-eval'` fuera de la CSP | Hay que marcar cada script del panel con un `nonce` y comprobarlo con el panel publicado |
| La lista de sectores del panel sin tope propio de página | `SectorAdmin` usa los 100 por defecto de Django; se ajusta con la reorganización del panel (queda como fallo esperado en `tests/core/test_rutas_protegidas.py`) |

## 8. Variables de entorno de seguridad
Todas son opcionales: si no están en el `.env`, vale el valor por defecto, que vive en `config/constantes/seguridad.py`. Cada una está explicada en `.env.example`.

| Variable | Qué controla | Por defecto |
|---|---|---|
| `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_SECURE_HSTS_PRELOAD` | HSTS también en subdominios y en la lista de precarga | encendidos si `DJANGO_DEBUG=false` |
| `DJANGO_CSP_OBLIGATORIA` | La política de contenido bloquea en vez de solo informar | `false` |
| `API_LIMITE_LISTA`, `API_LIMITE_DETALLE` | Pedidos por IP a las rutas de lista y de detalle | el valor de `API_LIMITE_ANONIMO` |
| `PANEL_INTENTOS_FALLIDOS_MAXIMOS` | Intentos fallidos antes del bloqueo (por usuario e IP) | 5 |
| `PANEL_MINUTOS_DE_BLOQUEO` | Cuánto dura el bloqueo | 15 |
| `PANEL_MINUTOS_DE_INACTIVIDAD` | Minutos sin actividad tras los que vence la sesión | 30 |
| `PANEL_PROXIES_DELANTE` | Proxies de confianza delante de la API, para leer la IP real | sin definir |

## 9. Cómo se verifica
| Qué | Dónde |
|---|---|
| Configuración de producción (`check --deploy --fail-level WARNING` limpio) y chequeo de `ADMIN_RUTA` | `tests/core/test_despliegue.py`, `tests/core/test_chequeos.py` |
| Cabeceras: CSP, HSTS, `nosniff`, `X-Frame-Options`, `Referrer-Policy` | `tests/core/test_cabeceras.py` |
| Rutas: parámetros raros, `/admin/`, errores sin detalles, listas del panel con tope | `tests/core/test_rutas_protegidas.py` |
| Acceso al panel: bloqueo y desbloqueo, Argon2, largo mínimo, sesión, registro sin contraseñas | `tests/core/test_acceso_panel.py` |
| API: 405 a las escrituras, límites por tipo de ruta | `tests/core/test_seguridad.py`, `tests/core/test_limites_por_ruta.py` |
| Ningún campo interno ni ruta fuera del contrato | `tests/censo/test_api_sin_campos_internos.py` |
| La planilla subida es un Excel de verdad | `tests/censo/test_subida_de_planilla.py` |
| Acceso de administración por la API y listado para placas | `tests/core/test_sesion_admin.py`, `tests/censo/test_placas.py` |
| Accesos de punta a punta | `tests/casos_de_uso/test_cu07_accesos.py` |
| Dependencias con fallos conocidos | `pip-audit`, job `seguridad` del CI |
| Dependencias al día | `.github/dependabot.yml`, una vez por semana |
| Secretos en el historial | job `seguridad` del CI: busca si alguna vez hubo un `.env` en git (solo informa) |
