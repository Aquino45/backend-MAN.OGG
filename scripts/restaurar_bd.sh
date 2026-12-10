#!/usr/bin/env bash
# Restaura un respaldo (hecho con scripts/respaldar_bd.sh) en una base del servicio `db`.
#
# Uso:      bash scripts/restaurar_bd.sh <base> <archivo.dump> [--reemplazar <base>]
# Ejemplo:  bash scripts/restaurar_bd.sh censo_restaurada respaldos/censo-2026-11-28.dump
#
# - Si la base no existe, la crea y restaura en ella. Es el camino recomendado: restaurar en
#   una base nueva, revisarla y recién después cambiar a ella (ver docs/OPERACION.md).
# - Si la base ya tiene tablas, SE NIEGA a restaurar encima. Para reemplazar su contenido hay
#   que confirmarlo escribiendo el nombre otra vez: --reemplazar <base>.
# - Restaura en una sola transacción: si algo falla, la base queda como estaba.
# - Usa el pg_restore del contenedor de la base; el usuario y el puerto salen de su entorno.
# - Se corre desde la raíz del repo, con la base levantada (`docker compose up -d db`).
set -euo pipefail

uso() {
  echo "Uso: bash scripts/restaurar_bd.sh <base> <archivo.dump> [--reemplazar <base>]" >&2
}

if [ "$#" -ne 2 ] && [ "$#" -ne 4 ]; then
  uso
  exit 2
fi
base=$1
archivo=$2
confirmada=""
if [ "$#" -eq 4 ]; then
  if [ "$3" != "--reemplazar" ]; then
    uso
    exit 2
  fi
  confirmada=$4
fi

case "$base" in
  *[!A-Za-z0-9_]* | "")
    echo "El nombre de la base solo lleva letras, números y guion bajo." >&2
    exit 2
    ;;
esac

if [ ! -s "$archivo" ]; then
  echo "No existe el respaldo $archivo, o está vacío." >&2
  exit 1
fi

# Corre un programa de PostgreSQL dentro del servicio db, con su usuario y su puerto.
en_la_bd() {
  docker compose exec -T db sh -c \
    'programa=$1; shift; exec "$programa" --username "$POSTGRES_USER" --port "$PGPORT" "$@"' \
    en_la_bd "$@"
}

consulta() {
  en_la_bd psql --dbname "$1" --no-align --tuples-only --set ON_ERROR_STOP=1 --command "$2"
}

# Tablas propias de la base: las que crean las extensiones (PostGIS) no cuentan.
TABLAS_PROPIAS="SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE c.relkind IN ('r', 'p')
    AND n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\\_%'
    AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype = 'e')"

existe=$(consulta postgres "SELECT count(*) FROM pg_database WHERE datname = '$base'")
opciones_de_reemplazo=()
if [ "$existe" = "0" ]; then
  en_la_bd createdb "$base"
  echo "Base «$base» creada."
else
  tablas=$(consulta "$base" "$TABLAS_PROPIAS")
  if [ "$tablas" != "0" ]; then
    if [ "$confirmada" != "$base" ]; then
      echo "La base «$base» no está vacía ($tablas tablas). No se restaura encima." >&2
      echo "Restaura en una base nueva o confirma el reemplazo: --reemplazar $base" >&2
      exit 1
    fi
    echo "Se reemplaza el contenido de «$base» ($tablas tablas), como se confirmó."
    echo "Si no hiciste un respaldo de «$base» antes, este es el momento de cortar (Ctrl+C)."
    opciones_de_reemplazo=(--clean --if-exists)
  fi
fi

docker compose exec -T db sh -c \
  'base=$1; shift; exec pg_restore --username "$POSTGRES_USER" --port "$PGPORT" --dbname "$base" --single-transaction --exit-on-error "$@"' \
  pg_restore "$base" ${opciones_de_reemplazo[@]+"${opciones_de_reemplazo[@]}"} < "$archivo"

echo "Respaldo $archivo restaurado en «$base» ($(consulta "$base" "$TABLAS_PROPIAS") tablas)."
