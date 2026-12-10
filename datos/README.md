# Datos del repo

Aquí solo viven los datos que **pueden ser públicos**. Los repos del proyecto son públicos.

## `sectores/sectores-utm18s-v1.geojson` (vigente)
- **Qué es:** los 5 sectores definitivos del campus UPeU Ñaña, en UTM 18S (EPSG:32718). Ninguno es provisional (`provisional: false`). Cada sector trae `id`, `nombre` («Sector N»), `provisional`, `trazo` y `fuente`.
- **Origen:** el DXF de los sectores trazado por Risc y validado con la EP de Ingeniería Ambiental (el sector lo da el color de la polilínea: rojo 1, amarillo 2, verde 3, celeste 4 y azul 5). El DXF llegó corrido: el trazo completo se trasladó **9 m al este y 14 m al norte**, ajustado contra los caminos de la imagen satelital (confirmado por Cristhian el 08/12/2026). Fuera de eso no cambia la forma: redondeo al centímetro y anillo cerrado. El DXF no entra al repo.
- **Áreas:** S1 3,66 ha · S2 11,33 · S3 6,67 · S4 15,43 · S5 10,75 · total **47,84 ha**. Sin traslapes; entre vecinos quedan huecos de menos de 1 m. El trazo deja fuera de todo sector la vereda diagonal del S1, la rotonda y el edificio largo.
- **Copia literal** del archivo fuente del proyecto. SHA-256: `a874a36355a65a0dfdc5442312b45150a17408129a7fa1734321404cfef06227`.
- **Licencia:** trazo propio del proyecto; el contorno no sale de OpenStreetMap.
- **Cargarlo:** `docker compose run --rm api python manage.py importar_sectores datos/sectores/sectores-utm18s-v1.geojson`

## `demo/arboles-demo-v1.json` (vigente)
- **Qué es:** los 73 árboles simulados de los sectores 2 a 5 (`demo: true`), con los mismos códigos y datos que la v0. Solo cambian `lat` y `lon` de 36, que con los sectores v1 quedaban fuera de su sector: con la v1, ninguno queda fuera.
- **Copia literal** del archivo fuente del proyecto. SHA-256: `241a6006845ba6af293814317248e9500950f2dac6352690e4f56d8179c75a40`.
- **Cargarlo** (después de los sectores): `docker compose run --rm api python manage.py cargar_demo datos/demo/arboles-demo-v1.json`. `completar-ejemplo-v1.json` sigue valiendo sin cambios.

## Históricos: `sectores-utm18s-v0.geojson` y `arboles-demo-v0.json`
Siguen en el repo **solo porque los tests los usan como accesorio**; ya no se cargan en una BD.
- `sectores-utm18s-v0.geojson`: el Sector 1 de un croquis (foto del plano del campus, 08/10/2026, georreferenciado con 4 puntos de control, error de 5 a 11 m) y S2 a S5 como propuesta provisional (`provisional: true`), 50,16 ha. SHA-256: `a6d817ff6eb0a345b49df24a87d97e2918263f7eb2d2052f3a982fd135a645b1`. Su límite exterior sale del contorno del campus en OpenStreetMap (way 701396579): © colaboradores de OpenStreetMap, licencia ODbL (https://www.openstreetmap.org/copyright).
- `arboles-demo-v0.json`: los 73 simulados ubicados sobre los sectores v0.

## La planilla de la brigada NO entra al repo
`arb2-corregido.xlsx` (hoja `Registro_Campo`) son datos crudos del censo. Nunca se copia ni se sube aquí.
Se importa por una ruta local, montándola de solo lectura en el contenedor:

```
MSYS_NO_PATHCONV=1 docker compose run --rm -v /ruta/local/arb2-corregido.xlsx:/tmp/arb2-corregido.xlsx:ro api python manage.py importar_planilla /tmp/arb2-corregido.xlsx --seco
```

Quita `--seco` para escribir en la BD. Importa antes los sectores. Monta el archivo **con su nombre real**: la `fuente` de cada árbol lo cita.
