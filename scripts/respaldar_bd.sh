#!/usr/bin/env bash
# Respalda una base de datos del servicio `db` (docker compose) en un archivo.
#
# Uso:      bash scripts/respaldar_bd.sh <base> <archivo.dump>
# Ejemplo:  bash scripts/respaldar_bd.sh censo_arboreo respaldos/censo-2026-11-28.dump
#
# - Usa el pg_dump del propio contenedor de la base: la misma versión que el servidor.
# - El usuario y el puerto salen del entorno del contenedor; aquí no se lee ni se escribe
#   ninguna clave.
# - No pisa un archivo que ya existe, y si el respaldo falla no deja un archivo a medias.
# - Se corre desde la raíz del repo, con la base levantada (`docker compose up -d db`).
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Uso: bash scripts/respaldar_bd.sh <base> <archivo.dump>" >&2
  exit 2
fi
base=$1
archivo=$2

case "$base" in
  *[!A-Za-z0-9_]* | "")
    echo "El nombre de la base solo lleva letras, números y guion bajo." >&2
    exit 2
    ;;
esac

if [ -e "$archivo" ]; then
  echo "Ya existe $archivo. Un respaldo no se pisa: elige otro nombre." >&2
  exit 1
fi

parcial="$archivo.parcial"
trap 'rm -f "$parcial"' EXIT

docker compose exec -T db sh -c \
  'exec pg_dump --username "$POSTGRES_USER" --port "$PGPORT" --format=custom --dbname "$1"' \
  pg_dump "$base" > "$parcial"

if [ ! -s "$parcial" ]; then
  echo "El respaldo de «$base» salió vacío: no se guardó nada." >&2
  exit 1
fi
mv "$parcial" "$archivo"
trap - EXIT
echo "Respaldo de «$base» guardado en $archivo ($(wc -c < "$archivo" | tr -d ' ') bytes)."
