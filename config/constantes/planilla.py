"""Planilla de la brigada: hoja, columnas, formatos de lectura y coordenadas que trae."""

HOJA_PLANILLA = "Registro_Campo"
"""Nombre de la hoja de la planilla clásica de la brigada. Se lee igual que cualquier otra hoja que
traiga las columnas mínimas: el nombre ya no se exige."""

COLUMNAS_PLANILLA = {
    "Código por ubicación": "codigo",
    "Sector": "sector",
    "Fecha": "fecha_registro",
    "Brigada": "brigada",
    "Tipo de individuo": "tipo_individuo",
    "Nombre común": "nombre_comun",
    "Nombre científico": "nombre_cientifico",
    "Identificación": "identificacion",
    "Origen": "origen",
    "Condición de conservación": "condicion_conservacion",
    "UTM Este (m)": "utm_este_m",
    "UTM Norte (m)": "utm_norte_m",
    "Altura total (m)": "altura_total_m",
    "DAP (cm)": "dap_cm",
    "Diámetro copa N-S (m)": "copa_ns_m",
    "Diámetro copa E-O (m)": "copa_eo_m",
    "Estado general": "estado_general",
    "Estado de copa": "estado_copa",
    "Tronco / daños": "tronco_danos",
    "Raíces / base": "raices_base",
    "Interferencia / entorno": "interferencia_entorno",
    "Foto árbol": "foto_archivo",
    "Foto detalle": "foto_detalle_archivo",
    "Observaciones": "observaciones",
    "Control de registro": "control_registro",
    "CO₂ almacenado (kg CO₂e)": "co2_almacenado_kg",
    "CO₂ capturado anual (kg CO₂/año)": "co2_captura_anual_kg",
}
"""Encabezado exacto de la hoja -> campo del modelo. Es el único lugar con nombres de columna.

`control_registro` se lee pero no se guarda: es una fórmula de control, no un dato del árbol.
"""

ENCABEZADOS_ALIAS_PLANILLA = {
    "codigo": ("Código árbol",),
    "utm_este_m": ("Este",),
    "utm_norte_m": ("Norte",),
}
"""Otros encabezados con que la planilla puede nombrar un campo, en orden de preferencia: el de
`COLUMNAS_PLANILLA` gana sobre estos. «Código árbol» es el de las planillas viejas."""

CAMPOS_MINIMOS_PLANILLA = ("sector", "nombre_comun", "nombre_cientifico")
"""Campos cuya columna debe existir para que una hoja sirva (además de las coordenadas: el par UTM
o el par Latitud/Longitud). Las demás columnas son opcionales: una ausente se lee como vacía."""

COLUMNAS_OPCIONALES_PLANILLA = {
    "Grupo": "grupo",
}
"""Columnas que la planilla puede traer o no: sin ellas se lee igual. Las demás columnas que no
están aquí ni en `COLUMNAS_PLANILLA` se ignoran."""

CAMPOS_NUMERICOS_PLANILLA = frozenset(
    {"altura_total_m", "dap_cm", "copa_ns_m", "copa_eo_m", "co2_almacenado_kg"}
    | {"co2_captura_anual_kg", "utm_este_m", "utm_norte_m"}
)
"""Campos de la planilla que deben ser números."""

MEDIDAS_OPCIONALES_PLANILLA = frozenset(
    {"altura_total_m", "dap_cm", "copa_ns_m", "copa_eo_m", "co2_almacenado_kg"}
    | {"co2_captura_anual_kg"}
)
"""Medidas opcionales de la planilla (decisión del stakeholder, 09/12/2026): si traen un texto o
un número fuera de rango, el valor no se guarda, queda como nota en `observaciones` y el registro
no se manda a revisión por eso."""

CAMPOS_CON_NOTA_PLANILLA = MEDIDAS_OPCIONALES_PLANILLA
"""Campos cuyo texto no numérico (p. ej. «No estimable») queda como nota en `observaciones`."""

CAMPOS_NOTA_SIN_BLOQUEO_PLANILLA = MEDIDAS_OPCIONALES_PLANILLA
"""Campos cuyo texto no numérico o fuera de rango no manda el registro a revisión."""

FORMATO_CODIGO_CALCULADO = "S{sector:02d}-A{orden:03d}"
"""Misma regla de la fórmula de la planilla: sector con 2 dígitos y orden en el sector con 3."""

FORMATO_NOTA_PLANILLA = "{encabezado} en planilla: {texto}"
FORMATO_NOTA_FUERA_DE_RANGO = (
    "{encabezado} en planilla: {texto} (fuera de rango: {rango}; no se guardó)"
)
"""Texto que se agrega a `observaciones` cuando DAP o copa no son números."""

SEPARADOR_NOTAS = "; "
"""Une las observaciones de la fila con las notas de la importación."""

FORMATOS_FECHA_PLANILLA = ("%d/%m/%Y", "%Y-%m-%d")
"""Formatos aceptados cuando la fecha viene como texto."""

FILA_ENCABEZADOS_PLANILLA = 1
"""Fila de la hoja donde están los encabezados."""

CAMPOS_DE_UBICACION_PLANILLA = ("utm_este_m", "utm_norte_m")
"""Campos de la planilla que forman la ubicación de un árbol."""

ENCABEZADOS_LATITUD_PLANILLA = ("Latitud", "Lat")
ENCABEZADOS_LONGITUD_PLANILLA = ("Longitud", "Long", "Lon")
"""Encabezados que la planilla puede traer en lugar de «UTM Este (m)» y «UTM Norte (m)». La
primera columna del par ocupa el lugar del este y la segunda el del norte."""

CAMPO_HOJA_ORIGEN = "hoja_origen"
CAMPO_FILA_EN_HOJA = "fila_hoja"
"""Claves con que la lectura anota en cada fila su hoja y su número de fila dentro de esa hoja."""

ERRORES_DE_FORMULA_EXCEL = frozenset(
    {"#REF!", "#VALUE!", "#N/A", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!"}
)
"""Valores que Excel guarda cuando una fórmula falla: se leen como celda vacía."""

AVISO_CELDAS_CON_ERROR_DE_FORMULA = "{cantidad} celdas con error de fórmula se leyeron como vacías"
"""Aviso del lote cuando hubo celdas con `ERRORES_DE_FORMULA_EXCEL`."""

AVISO_HOJAS_IGNORADAS = "Hojas ignoradas por no traer las columnas mínimas: {hojas}"
"""Aviso del lote con las hojas del libro que no son registros de árboles (resúmenes, gráficos)."""

MENSAJE_FALTAN_COLUMNAS = "Faltan columnas en la planilla: {columnas}"
MENSAJE_FALTAN_COLUMNAS_EN_HOJA = "Faltan columnas en la planilla (hoja «{hoja}»): {columnas}"
"""Error cuando ninguna hoja trae las columnas mínimas: nombra las de la hoja más cercana."""

CAMPO_COORDENADAS_NO_RECONOCIDAS = "coordenadas_no_reconocidas"
"""Clave con que la lectura anota en la fila el texto de unas coordenadas no reconocidas."""

FORMATO_COORDENADAS_NO_RECONOCIDAS = "Latitud {primera}; Longitud {segunda}"
"""Cómo se muestra, en el motivo de la fila, lo que traían las columnas de coordenadas."""

TEXTO_CELDA_VACIA_COORDENADAS = "(vacío)"
"""Lo que se muestra de una celda de coordenadas sin valor."""

ENCABEZADO_COORDENADAS_NO_RECONOCIDAS = "Latitud / Longitud"
"""Columna que los reportes nombran cuando las coordenadas no se pudieron leer."""

AVISO_COLUMNAS_COORDENADAS_CON_UTM = (
    "Columnas Latitud/Longitud con valores UTM: se tomaron como UTM"
)
"""Aviso del lote cuando las columnas Latitud/Longitud traen valores de 6 y 7 cifras."""

PATRON_ROTULO_SECTOR_PLANILLA = r"S\s*(\d+)"
"""Rótulo con que la planilla puede nombrar un sector en lugar del número («S01»); sin distinguir
mayúsculas."""

CAMPOS_DONDE_CERO_ES_SIN_DATO = frozenset({"co2_captura_anual_kg"})
"""Un árbol vivo no captura exactamente 0 kg al año: ese 0 viene de una celda vacía de la planilla
(zona 3, `borrador!B37`), así que se lee como «Sin dato»."""

COLUMNA_PERIMETRO = "Perímetro medido a 1.30 m (cm)"
"""Columna de las planillas v4 con la medida de campo de la que sale el DAP."""

DAP_VECES_PARA_SER_PERIMETRO = 2
"""Un DAP guardado que es más del doble de perímetro/π es en realidad un perímetro (π veces)."""
