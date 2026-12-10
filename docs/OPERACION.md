# Operación del back — respaldar, restaurar, migrar y volver atrás

Guía para quien opera el sistema. Todos los comandos se corren en Git Bash, **desde la raíz del repo** y con la base levantada (`docker compose up -d db`). El nombre de tu base es el valor de `POSTGRES_DB` de tu `.env`; en los ejemplos aparece como `<base>`.

Los scripts usan los programas de PostgreSQL del propio contenedor de la base (misma versión que el servidor). El usuario y el puerto salen del entorno del contenedor: no piden ni muestran ninguna clave.

## 1. Reglas que no se rompen
- **Respaldo antes de todo lo que cambia la base:** migrar, importar una planilla grande, restaurar.
- **Los respaldos van fuera del repo.** El repo es público y un respaldo trae todos los datos, también los usuarios del panel. Usa una carpeta hermana, por ejemplo `../respaldos-censo/`.
- **Nunca `docker compose down -v`:** borra el volumen con todos los datos. Para apagar: `docker compose down`.
- Un respaldo que no se probó restaurando no cuenta como respaldo (§ 3).

## 2. Respaldar
```bash
mkdir -p ../respaldos-censo
bash scripts/respaldar_bd.sh <base> ../respaldos-censo/censo-$(date +%Y-%m-%d-%H%M).dump
```
- Guarda la base entera en un archivo (formato propio de `pg_dump`).
- No pisa un archivo que ya existe y, si falla, no deja un archivo a medias.

## 3. Restaurar en una base nueva (y revisar)
Es el camino normal: la base de trabajo no se toca.
```bash
bash scripts/restaurar_bd.sh <base>_revision ../respaldos-censo/<archivo>.dump
```
- Si `<base>_revision` no existe, la crea.
- Restaura en una sola transacción: si algo falla, la base queda como estaba.

Para revisar la copia, levanta la API mirando a ella sin cambiar tu `.env`:
```bash
docker compose run --rm --no-deps -e POSTGRES_DB=<base>_revision api python manage.py showmigrations censo
docker compose run --rm --no-deps -e POSTGRES_DB=<base>_revision api python manage.py shell -c "from apps.censo.models import Arbol, Sector; print(Sector.objects.count(), 'sectores,', Arbol.todos.count(), 'árboles')"
```
Cuando ya no haga falta, bórrala:
```bash
docker compose exec -T db sh -c 'dropdb --username "$POSTGRES_USER" --port "$PGPORT" "$1"' dropdb <base>_revision
```

## 4. Volver atrás (reemplazar la base de trabajo con un respaldo)
Solo cuando la base de trabajo quedó mal y ya revisaste el respaldo como en § 3.
```bash
# 1. Guarda cómo está ahora, por si acaso
bash scripts/respaldar_bd.sh <base> ../respaldos-censo/antes-de-volver-atras-$(date +%Y-%m-%d-%H%M).dump
# 2. Apaga la API para que nadie escriba mientras tanto
docker compose stop api
# 3. Reemplaza el contenido: hay que confirmar escribiendo el nombre de la base otra vez
bash scripts/restaurar_bd.sh <base> ../respaldos-censo/<archivo>.dump --reemplazar <base>
# 4. Levanta la API
docker compose up -d api
```
- Sin `--reemplazar <base>`, el script **se niega** a restaurar encima de una base que ya tiene tablas.
- El reemplazo va en una sola transacción: si falla a la mitad, la base queda como estaba antes del paso 3.
- Si el respaldo es de una versión anterior del código, deja el código en esa versión o migra después (§ 5).

## 5. Migrar
```bash
# 1. Respaldo (§ 2)
# 2. Mira qué falta aplicar
docker compose run --rm api python manage.py showmigrations --plan | tail -20
# 3. Aplica
docker compose run --rm api python manage.py migrate
# 4. Comprueba que no quedó nada pendiente ni cambios sin migración
docker compose run --rm api python manage.py migrate --check
docker compose run --rm api python manage.py makemigrations --check --dry-run
```
**Si una migración sale mal:** no la arregles a mano en la base. Vuelve atrás con el respaldo del paso 1 (§ 4) y avisa.

**Deshacer una migración sin respaldo** solo vale si esa migración se puede revertir sin perder datos:
```bash
docker compose run --rm api python manage.py migrate censo <número de la migración anterior>
```
Una migración que borra columnas o mueve datos no siempre vuelve igual. Ante la duda, el respaldo.

## 6. Cifrar un respaldo antes de sacarlo de la PC
Un respaldo trae todos los datos y las cuentas del panel. Si va a salir de la PC (un pendrive, un correo, una carpeta en la nube), **se cifra antes** y lo que sale es el archivo cifrado. Git Bash ya trae `gpg`.
```bash
# Cifrar: pide una frase de paso dos veces y crea <archivo>.dump.gpg (AES de 256 bits)
gpg --symmetric --cipher-algo AES256 ../respaldos-censo/<archivo>.dump
# Comprobar que se puede abrir antes de confiar en él (pide la frase)
gpg --decrypt ../respaldos-censo/<archivo>.dump.gpg | cmp - ../respaldos-censo/<archivo>.dump && echo "El cifrado abre y es idéntico"
```
Para restaurar desde un respaldo cifrado, primero se descifra y después se sigue con § 3:
```bash
gpg --decrypt --output ../respaldos-censo/<archivo>.dump ../respaldos-censo/<archivo>.dump.gpg
```
- **La frase de paso no viaja con el archivo** ni se escribe en el repo, en un chat o en un correo: se pasa por otro canal (en persona o por teléfono).
- Usa una frase larga (cuatro o cinco palabras). Si se pierde, el respaldo cifrado no se puede abrir.
- El respaldo sin cifrar se queda en la PC, en la carpeta de respaldos; no se sube a ningún lado.

## 7. Pruebas de persistencia
Demuestran, sobre PostgreSQL de verdad, que los datos no se pierden. Solo crean y borran bases que empiezan con `prueba_`; nunca tocan la base de trabajo.

| Prueba | Qué demuestra | Cómo se corre |
|---|---|---|
| P-01 | Respaldo y restauración: la copia tiene los mismos conteos por tabla y las mismas respuestas de la API | `bash tests/persistencia/p01_respaldo_y_restauracion.sh` |
| P-02 | Migraciones: de cero a la última sin errores, y sin perder filas sobre una base con datos | `docker compose run --rm --no-deps -e POSTGRES_DB=prueba_migraciones api pytest -m persistencia tests/persistencia/test_p02_migraciones.py` |
| P-03 | Reinicio: los datos siguen ahí después de reiniciar la base de datos | **Solo en el CI** (`tests/persistencia/p03_reinicio.sh` se niega a correr en una PC) |
| P-04 | Historial: cada alta, cambio y borrado deja su fila con usuario u origen | `docker compose run --rm --no-deps api pytest tests/persistencia/test_p04_historial.py` |

Al terminar no debe quedar ninguna base de prueba:
```bash
bash tests/persistencia/sin_bases_de_prueba.sh
```
Con `pytest` a secas, P-01 a P-03 se saltan y dicen con qué comando se corren.
