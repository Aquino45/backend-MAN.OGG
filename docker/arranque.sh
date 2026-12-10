#!/bin/sh
set -eu

python manage.py collectstatic --noinput
python manage.py migrate --noinput

PUERTO="${PORT:-${API_PUERTO:-8000}}"
WORKERS="${GUNICORN_WORKERS:-2}"
TIMEOUT="${GUNICORN_TIMEOUT:-60}"

exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PUERTO}" \
    --workers "${WORKERS}" \
    --timeout "${TIMEOUT}" \
    --access-logfile - \
    --error-logfile -
