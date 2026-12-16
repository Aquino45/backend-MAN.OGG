"""Seguridad: valores por defecto de variables opcionales del entorno, textos y nombres fijos."""

INTENTOS_FALLIDOS_MAXIMOS_POR_DEFECTO = 5
"""Intentos fallidos al panel antes del bloqueo temporal (`PANEL_INTENTOS_FALLIDOS_MAXIMOS`)."""

MINUTOS_DE_BLOQUEO_POR_DEFECTO = 15
"""Minutos que dura el bloqueo del acceso al panel (`PANEL_MINUTOS_DE_BLOQUEO`)."""

MINUTOS_DE_INACTIVIDAD_POR_DEFECTO = 30
"""Minutos sin actividad tras los que vence la sesión del panel (`PANEL_MINUTOS_DE_INACTIVIDAD`)."""

SEGUNDOS_POR_MINUTO = 60
"""Para pasar los minutos del entorno a los segundos que piden Django y la sesión."""

LARGO_MINIMO_CLAVE = 12
"""Caracteres mínimos de la contraseña de quien entra al panel."""

TOPE_MOSTRAR_TODO_ADMIN = 200
"""Máximo de filas de una lista del panel con «mostrar todo» (`list_max_show_all`)."""

RUTA_ADMIN_POR_DEFECTO = "admin/"
"""Ruta del panel que buscan los robots; la configuración real debe ser otra."""

CDN_OPENLAYERS = "https://cdn.jsdelivr.net"
"""Origen desde el que el panel carga `ol.js` y `ol.css` (OpenLayers)."""

ESQUEMAS_DE_IMAGEN_EN_LINEA = ("data:", "blob:")
"""Imágenes que el panel arma en el propio navegador (iconos en línea y lienzos del mapa)."""

ESQUEMAS_DE_FUENTE_EN_LINEA = ("data:",)
"""Tipografías que la hoja del panel trae incrustadas."""

CABECERAS_DE_IP_TRAS_PROXY = ("HTTP_X_FORWARDED_FOR", "REMOTE_ADDR")
"""De dónde se lee la IP de quien entra si hay proxies de confianza (`PANEL_PROXIES_DELANTE`)."""

PLANTILLA_BLOQUEO = "core/bloqueo.html"
"""Pantalla que ve quien supera el límite de intentos fallidos."""

CODIGO_HTTP_BLOQUEO = 429
"""Código HTTP de la pantalla de bloqueo."""

TITULO_BLOQUEO = "Acceso bloqueado"
MENSAJE_BLOQUEO = "Demasiados intentos."
INDICACION_BLOQUEO_ANTES = "Espera"
INDICACION_BLOQUEO_DESPUES = "minutos y vuelve a probar."
"""Textos de la pantalla de bloqueo: «Demasiados intentos. Espera N minutos y vuelve a probar.»"""

NOMBRE_REGISTRO_ACCESOS = "censo.accesos"
"""Nombre del registro (logger) donde quedan los ingresos, los intentos fallidos y las salidas."""

FORMATO_REGISTRO_ACCESOS = "%(asctime)s %(levelname)s %(name)s %(message)s"
"""Formato de cada línea del registro de accesos."""

MENSAJE_INGRESO_CORRECTO = "ingreso correcto usuario=%s ip=%s"
MENSAJE_INGRESO_FALLIDO = "ingreso fallido usuario=%s ip=%s"
MENSAJE_SALIDA = "salida usuario=%s ip=%s"
"""Una línea por evento: el usuario y la IP, nunca la contraseña ni el cuerpo del pedido."""

LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO = 150
"""Lo más que se anota de un nombre de usuario en el registro (el largo máximo de un usuario de
Django); lo que pase de ahí se corta."""

CARACTER_NO_IMPRIMIBLE_EN_REGISTRO = "?"
"""Por qué se cambia cada salto de línea o carácter de control de un nombre de usuario anotado."""

VALOR_DESCONOCIDO = "desconocido"
"""Lo que se anota cuando un evento no trae usuario o IP."""

ID_CHEQUEO_RUTA_ADMIN = "core.W001"
AVISO_RUTA_ADMIN = "ADMIN_RUTA vale «admin/», el nombre que buscan los robots."
SUGERENCIA_RUTA_ADMIN = (
    "Cambia ADMIN_RUTA en el entorno por una ruta propia, p. ej. «panel-censo/»."
)
"""Aviso de `check --deploy` cuando el panel está en la ruta por defecto."""

AMBITO_LIMITE_LISTA = "lista"
AMBITO_LIMITE_DETALLE = "detalle"
"""Ámbitos del límite de pedidos por tipo de ruta."""

TERMINO_RUTA_DETALLE = ">"
"""Una ruta que termina en un parámetro (`<codigo>`) es de detalle; el resto, de lista."""

MINUTOS_DE_SESION_DE_ADMIN_API = 60
"""Minutos que vale el token de administración de la API, desde que se entra."""

ESQUEMA_DEL_TOKEN = "Bearer"
"""Esquema del encabezado `Authorization` que trae el token."""

SAL_DEL_TOKEN_DE_ADMIN = "censo.sesion-admin"
"""Separa la firma de estos tokens de cualquier otra firma hecha con `SECRET_KEY`."""

LARGO_MAXIMO_DE_CLAVE = 128
"""Lo más largo que se acepta como contraseña al entrar: evita gastar cómputo en textos enormes."""

MENSAJE_CREDENCIALES_INCORRECTAS = "Usuario o clave incorrectos."
MENSAJE_SIN_SESION_DE_ADMIN = "Falta iniciar sesión o la sesión venció."
MENSAJE_SIN_ACCESO_DE_ADMIN = "Esta cuenta no tiene acceso de administración."
MENSAJE_DEMASIADOS_INTENTOS = "Demasiados intentos. Espera unos minutos y vuelve a probar."
"""Textos de error del acceso de administración."""
