# Datos del repo

Aquí solo viven los datos que **pueden ser públicos**. Los repos del proyecto son públicos.

## `sectores/sectores-utm18s-v0.geojson`
- **Qué es:** los 5 sectores del campus UPeU Ñaña, en UTM 18S (EPSG:32718). S2 a S5 llevan `provisional: true`.
- **Origen:** croquis de la zona 1 (foto del plano del campus, 08/10/2026), georreferenciado con 4 puntos de control (error de 5 a 11 m). El límite exterior sale del contorno del campus en OpenStreetMap (way 701396579).
- **Copia literal** del archivo fuente del proyecto. SHA-256: `a6d817ff6eb0a345b49df24a87d97e2918263f7eb2d2052f3a982fd135a645b1`.
- **Licencia:** Contorno del campus © colaboradores de OpenStreetMap, licencia ODbL (https://www.openstreetmap.org/copyright).
- **Cargarlo:** `docker compose run --rm api python manage.py importar_sectores datos/sectores/sectores-utm18s-v0.geojson`

## `especies/historias-v0.json`
- **Qué es:** historia, datos curiosos, fuentes y confianza de 20 especies del campus, para la cartilla de especie. Texto de contenido (no son datos del censo), con sus enlaces de fuente. Los avisos internos del documento original van en `notas_revision` y no se publican.
- **Confianza:** alta (8), media (8) y baja (4: Molle chileno, Pino, Cupania y Mimosa, fichas provisionales a nivel de género que se publican a propósito, con `provisional: true`). Se editan después en el panel.
- **Cargarlo:** `docker compose run --rm api python manage.py cargar_historias_especies datos/especies/historias-v0.json --seco` (ensayo; quita `--seco` para guardar, con `pg_dump` antes). Crea las especies que faltan y vincula sus árboles. Sin `--actualizar` solo llena lo vacío y nunca pisa lo editado en el panel.

## `especies/historias-parte-2-v0.json`
- **Qué es:** la parte 2 del contenido: 39 fichas y 9 sinónimos (nombres alternativos de especies que ya tienen ficha, sin ficha propia). Mismo formato que la parte 1, con tres añadidos: `alias` (otros nombres de la especie), `esperar_planilla` y la lista `sinonimos` (`de`, `alias`, `nota`).
- **Fuentes:** «Sitio — enlace» (p. ej. «Wikipedia — https://…»), una por línea; el nombre del sitio y el enlace van separados por « — ».
- **`esperar_planilla: true`** (18 fichas de nombre científico incierto): no se crea la especie hasta que haya árboles sin especie con ese nombre común; entonces se crea con el nombre científico **exacto** de la planilla y se vinculan sus árboles. Si los árboles traen varios científicos o ninguno, el comando la lista como pendiente. Vuelve a correrlo después de subir cada Excel.
- **Cargarlo:** primero la parte 1 y luego esta: `docker compose run --rm api python manage.py cargar_historias_especies datos/especies/historias-parte-2-v0.json --seco` (ensayo; quita `--seco` para guardar, con `pg_dump` antes). Es idempotente y sin `--actualizar` nunca pisa lo editado en el panel.

## La planilla de la brigada NO entra al repo
Columnas mínimas por hoja: `Sector`, `Nombre común`, `Nombre científico` y las coordenadas (`UTM Este (m)` y `UTM Norte (m)`, o `Este` y `Norte`, o `Latitud` y `Longitud`). El código sale de `Código por ubicación` (o `Código árbol`). Se leen todas las hojas que las traen; las demás (resúmenes, gráficos) se ignoran y el reporte las nombra. Las demás columnas son opcionales.

`arb2-corregido.xlsx` (hoja `Registro_Campo`) son datos crudos del censo. Nunca se copia ni se sube aquí.
Se importa por una ruta local, montándola de solo lectura en el contenedor:

```
MSYS_NO_PATHCONV=1 docker compose run --rm -v /ruta/local/arb2-corregido.xlsx:/tmp/arb2-corregido.xlsx:ro api python manage.py importar_planilla /tmp/arb2-corregido.xlsx --seco
```

Quita `--seco` para escribir en la BD. Importa antes los sectores. Monta el archivo **con su nombre real**: la `fuente` de cada árbol lo cita.

## Las fotos de los árboles NO entran al repo
Los originales, el manifiesto y las fotos publicadas (`media/`) quedan fuera de git. El manifiesto es un `.csv` con `codigo`, `archivo` (relativo a la carpeta de originales), `incluir` (`si` o `no`) y `conservar_alto` (vacío, o la fracción del alto que se mantiene para cortar un sello). No se publican fotos con niños, adultos reconocibles sin consentimiento ni placas de auto.

```
docker compose run --rm -v "<originales>:/originales:ro" -v "<manifiesto.csv>:/manifiesto.csv:ro" api python manage.py importar_fotos /manifiesto.csv /originales --seco
```

Sin `--seco` escribe en `media/fotos-arboles/`. La carpeta queda igual al manifiesto: para retirar una foto, ponle `no` y vuelve a importar.
