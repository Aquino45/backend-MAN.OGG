#!/usr/bin/env bash
# P-03 · Reinicio: los datos siguen ahí después de reiniciar el servicio de base de datos.
#
# SOLO CORRE EN EL CI. Reinicia el servicio `db`, así que en una PC se niega a correr.
#
# 1. Siembra una base `prueba_…` y guarda su foto (conteos por tabla y respuestas de la API).
# 2. Reinicia el servicio de base de datos y espera a que vuelva a estar sano.
# 3. Compara la foto nueva con la guardada.
# Al terminar, pase lo que pase, borra la base y la carpeta temporal.
set -euo pipefail
source "$(dirname "$0")/comun.sh"

if [ "${CI:-}" != "true" ]; then
  echo "P-03 reinicia la base de datos: solo corre en el CI (variable CI=true)." >&2
  exit 1
fi

base="${PREFIJO_BASE_DE_PRUEBA}reinicio_$(date +%s)_$$"
carpeta=$(mktemp -d)
chmod 777 "$carpeta"  # la escribe el usuario del contenedor, que no es el del CI
archivo_de_test="tests/persistencia/test_p03_reinicio.py"

limpiar() {
  estado=$?
  borrar_base_de_prueba "$base" || true
  rm -rf "$carpeta"
  exit "$estado"
}
trap limpiar EXIT

echo "== 1. Sembrar la base ($base) y guardar su foto"
paso_de_pytest "$base" p03-antes "$archivo_de_test" \
  -v "$carpeta:/persistencia" -e PERSISTENCIA_CARPETA=/persistencia

echo "== 2. Reiniciar el servicio de base de datos"
docker compose restart db
docker compose up -d --wait db

echo "== 3. Comparar con la foto de antes"
paso_de_pytest "$base" p03-despues "$archivo_de_test" \
  -v "$carpeta:/persistencia" -e PERSISTENCIA_CARPETA=/persistencia

echo "P-03 en verde: los datos sobrevivieron al reinicio."
