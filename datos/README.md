# Datos del repo

Aquí solo viven los datos que **pueden ser públicos**. Los repos del proyecto son públicos.

## `sectores/sectores-utm18s-v1.geojson` (vigente)
- **Qué es:** los 5 sectores definitivos del campus UPeU Ñaña, en UTM 18S (EPSG:32718). Ninguno es provisional (`provisional: false`). Cada sector trae `id`, `nombre` («Sector N»), `provisional`, `trazo` y `fuente`.
- **Origen:** el DXF de los sectores trazado por Risc y validado con la EP de Ingeniería Ambiental (el sector lo da el color de la polilínea: rojo 1, amarillo 2, verde 3, celeste 4 y azul 5). El DXF llegó corrido: el trazo completo se trasladó **9 m al este y 14 m al norte**, ajustado contra los caminos de la imagen satelital (confirmado por Cristhian el 08/12/2026). Fuera de eso no cambia la forma: redondeo al centímetro y anillo cerrado. El DXF no entra al repo.
- **Áreas:** S1 3,66 ha · S2 11,33 · S3 6,67 · S4 15,43 · S5 10,75 · total **47,84 ha**. Sin traslapes; entre vecinos quedan huecos de menos de 1 m. El trazo deja fuera de todo sector la vereda diagonal del S1, la rotonda y el edificio largo.
- **Copia literal** del archivo fuente del proyecto. SHA-256: `a874a36355a65a0dfdc5442312b45150a17408129a7fa1734321404cfef06227`.
- **Licencia:** trazo propio del proyecto; el contorno no sale de OpenStreetMap.
- **Cargarlo:** `docker compose run --rm api python manage.py importar_sectores datos/sectores/sectores-utm18s-v1.geojson`

## Histórico: `sectores-utm18s-v0.geojson`
Sigue en el repo **solo porque los tests lo usan como accesorio**; ya no se carga en una BD.
- `sectores-utm18s-v0.geojson`: el Sector 1 de un croquis (foto del plano del campus, 08/10/2026, georreferenciado con 4 puntos de control, error de 5 a 11 m) y S2 a S5 como propuesta provisional (`provisional: true`), 50,16 ha. SHA-256: `a6d817ff6eb0a345b49df24a87d97e2918263f7eb2d2052f3a982fd135a645b1`. Su límite exterior sale del contorno del campus en OpenStreetMap (way 701396579): © colaboradores de OpenStreetMap, licencia ODbL (https://www.openstreetmap.org/copyright).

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
