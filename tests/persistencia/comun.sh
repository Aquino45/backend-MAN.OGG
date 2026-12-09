# Funciones comunes de las pruebas de persistencia que se manejan desde fuera del contenedor.
# Se cargan con `source`; se corren desde la raíz del repo, con la base levantada.

PREFIJO_BASE_DE_PRUEBA="prueba_"

# Corre un programa de PostgreSQL dentro del servicio db, con su usuario y su puerto.
en_la_bd() {
  docker compose exec -T db sh -c \
    'programa=$1; shift; exec "$programa" --username "$POSTGRES_USER" --port "$PGPORT" "$@"' \
    en_la_bd "$@"
}

# Corta si el nombre no es de una base desechable: nada de aquí toca la base real.
exigir_base_de_prueba() {
  case "$1" in
    "$PREFIJO_BASE_DE_PRUEBA"*) ;;
    *)
      echo "«$1» no empieza con «$PREFIJO_BASE_DE_PRUEBA»: no se toca." >&2
      exit 1
      ;;
  esac
}

borrar_base_de_prueba() {
  exigir_base_de_prueba "$1"
  en_la_bd dropdb --if-exists --force "$1"
}

listar_bases_de_prueba() {
  en_la_bd psql --dbname postgres --no-align --tuples-only \
    --command "SELECT datname FROM pg_database WHERE datname LIKE 'prueba\\_%' ORDER BY datname"
}

# Corre un paso de una prueba de persistencia sobre una base desechable.
#   paso_de_pytest <base> <fase> <archivo de test> [opciones de docker compose run…]
# Cada fase es exactamente un test: si pytest no dice «1 passed» (falló o se saltó), corta.
paso_de_pytest() {
  local base=$1 fase=$2 archivo=$3 salida
  shift 3
  exigir_base_de_prueba "$base"
  salida=$(docker compose run --rm --no-deps -T \
    -e POSTGRES_DB="$base" -e PERSISTENCIA_FASE="$fase" "$@" \
    api pytest -m persistencia -q -rs "$archivo" 2>&1) || {
    echo "$salida"
    echo "FALLO: la fase «$fase» no pasó." >&2
    exit 1
  }
  echo "$salida"
  case "$salida" in
    *"1 passed"*) ;;
    *)
      echo "FALLO: la fase «$fase» no corrió su test (¿se saltó?)." >&2
      exit 1
      ;;
  esac
}
