"""`check --deploy` en un proceso aparte con un entorno de producción de ejemplo."""

import os
import secrets
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
UN_ANO_EN_SEGUNDOS = str(365 * 24 * 60 * 60)
RUTA_DE_EJEMPLO = "panel-de-ejemplo/"


def _entorno_de_produccion():
    """El entorno actual con los valores de producción; la clave se genera y nunca se guarda."""
    entorno = dict(os.environ)
    entorno.update(
        {
            "DJANGO_DEBUG": "false",
            "DJANGO_SECURE_SSL_REDIRECT": "true",
            "DJANGO_SECURE_HSTS_SECONDS": UN_ANO_EN_SEGUNDOS,
            "DJANGO_SESSION_COOKIE_SECURE": "true",
            "DJANGO_CSRF_COOKIE_SECURE": "true",
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(64),
            "ADMIN_RUTA": RUTA_DE_EJEMPLO,
        }
    )
    for opcional in ("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", "DJANGO_SECURE_HSTS_PRELOAD"):
        entorno.pop(opcional, None)
    return entorno


def _manage(*argumentos, entorno):
    return subprocess.run(
        [sys.executable, "manage.py", *argumentos],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_check_deploy_con_valores_de_produccion_sale_limpio():
    resultado = _manage(
        "check", "--deploy", "--fail-level", "WARNING", entorno=_entorno_de_produccion()
    )

    assert resultado.returncode == 0, resultado.stderr
    assert "WARNING" not in resultado.stderr
    assert "no issues" in resultado.stdout


def test_check_deploy_con_debug_encendido_falla():
    entorno = _entorno_de_produccion()
    entorno["DJANGO_DEBUG"] = "true"

    resultado = _manage("check", "--deploy", "--fail-level", "WARNING", entorno=entorno)

    assert resultado.returncode != 0
    assert "security.W018" in resultado.stderr


def test_check_deploy_avisa_si_el_panel_esta_en_admin():
    entorno = _entorno_de_produccion()
    entorno["ADMIN_RUTA"] = "admin/"

    resultado = _manage("check", "--deploy", "--fail-level", "WARNING", entorno=entorno)

    assert resultado.returncode != 0
    assert "core.W001" in resultado.stderr


def test_sin_clave_secreta_la_configuracion_no_carga():
    entorno = _entorno_de_produccion()
    del entorno["DJANGO_SECRET_KEY"]

    resultado = _manage("check", entorno=entorno)

    assert resultado.returncode != 0
    assert "DJANGO_SECRET_KEY" in resultado.stderr
