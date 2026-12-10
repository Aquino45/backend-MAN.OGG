#!/usr/bin/env bash
# P-01 · Respaldo y restauración, de punta a punta, sobre bases desechables.
#
# Uso: bash tests/persistencia/p01_respaldo_y_restauracion.sh   (desde la raíz del repo)
#
# 1. Siembra una base `prueba_…` (migra y carga datos que pueden ser públicos).
# 2. La respalda con scripts/respaldar_bd.sh y la restaura en otra con scripts/restaurar_bd.sh.
# 3. Comprueba que restaurar encima de una base con datos se niega sin la confirmación, y que
#    con la confirmación funciona.
# 4. Compara las dos bases: mismos conteos por tabla y mismas respuestas de la API.
# Al terminar, pase lo que pase, borra las dos bases y el archivo del respaldo.
set -euo pipefail
source "$(dirname "$0")/comun.sh"

sufijo="$(date +%s)_$$"
origen="${PREFIJO_BASE_DE_PRUEBA}respaldo_origen_${sufijo}"
copia="${PREFIJO_BASE_DE_PRUEBA}respaldo_copia_${sufijo}"
carpeta=$(mktemp -d)
respaldo="$carpeta/respaldo.dump"
archivo_de_test="tests/persistencia/test_p01_respaldo_y_restauracion.py"

limpiar() {
  estado=$?
  borrar_base_de_prueba "$origen" || true
  borrar_base_de_prueba "$copia" || true
  rm -rf "$carpeta"
  exit "$estado"
}
trap limpiar EXIT

echo "== 1. Sembrar la base de origen ($origen)"
paso_de_pytest "$origen" p01-sembrar "$archivo_de_test"

echo "== 2. Respaldar y restaurar en una base nueva ($copia)"
bash scripts/respaldar_bd.sh "$origen" "$respaldo"
bash scripts/restaurar_bd.sh "$copia" "$respaldo"

echo "== 3. Restaurar encima de una base con datos"
if bash scripts/restaurar_bd.sh "$copia" "$respaldo" 2> "$carpeta/negativa.txt"; then
  echo "FALLO: restauró encima de una base con datos sin pedir la confirmación." >&2
  exit 1
fi
cat "$carpeta/negativa.txt"
bash scripts/restaurar_bd.sh "$copia" "$respaldo" --reemplazar "$copia"
if bash scripts/respaldar_bd.sh "$origen" "$respaldo" 2> "$carpeta/negativa.txt"; then
  echo "FALLO: pisó un respaldo que ya existía." >&2
  exit 1
fi
cat "$carpeta/negativa.txt"

echo "== 4. Comparar la copia con el origen"
paso_de_pytest "$origen" p01-comparar "$archivo_de_test" -e PERSISTENCIA_BASE_COPIA="$copia"

echo "P-01 en verde: la copia restaurada es igual a la base de origen."
