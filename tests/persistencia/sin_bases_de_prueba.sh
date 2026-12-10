#!/usr/bin/env bash
# Comprueba que no quedó ninguna base desechable (`prueba_…`) después de las pruebas.
#
# Uso: bash tests/persistencia/sin_bases_de_prueba.sh   (desde la raíz del repo)
# Sale con error y las lista si queda alguna. No borra nada.
set -euo pipefail
source "$(dirname "$0")/comun.sh"

bases=$(listar_bases_de_prueba)
if [ -n "$bases" ]; then
  echo "Quedaron bases de prueba sin borrar:" >&2
  echo "$bases" >&2
  exit 1
fi
echo "No queda ninguna base «${PREFIJO_BASE_DE_PRUEBA}…»."
