"""Acceso al panel: bloqueo por intentos, Argon2, clave larga, sesión que vence y registro."""

import importlib.util
import logging
import secrets
from datetime import timedelta
from pathlib import Path

import pytest
from axes.models import AccessAttempt
from django.conf import settings as ajustes
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from config.constantes.seguridad import (
    CODIGO_HTTP_BLOQUEO,
    LARGO_MINIMO_CLAVE,
    MENSAJE_BLOQUEO,
    MINUTOS_DE_INACTIVIDAD_POR_DEFECTO,
    NOMBRE_REGISTRO_ACCESOS,
    SEGUNDOS_POR_MINUTO,
)

RUTA_SETTINGS = Path(__file__).resolve().parents[2] / "config" / "settings.py"
LIMITE_DE_PRUEBA = 3
MINUTOS_DE_BLOQUEO_DE_PRUEBA = 15
CLAVE_MALA = "esta-clave-no-es-la-" + secrets.token_hex(4)
IP_DEL_CLIENTE_DE_PRUEBA = "127.0.0.1"


@pytest.fixture(autouse=True)
def axes_limpio(settings):
    cache.clear()
    settings.AXES_FAILURE_LIMIT = LIMITE_DE_PRUEBA
    settings.AXES_COOLOFF_TIME = timedelta(minutes=MINUTOS_DE_BLOQUEO_DE_PRUEBA)
    yield
    cache.clear()


@pytest.fixture
def clave_buena():
    return "Clave-" + secrets.token_urlsafe(12)


@pytest.fixture
def persona(django_user_model, clave_buena):
    return django_user_model.objects.create_user(
        "persona", password=clave_buena, is_staff=True, is_superuser=True
    )


@pytest.fixture
def otra_persona(django_user_model, clave_buena):
    return django_user_model.objects.create_user(
        "otra_persona", password=clave_buena, is_staff=True, is_superuser=True
    )


def _entrar(cliente, usuario, clave):
    return cliente.post(reverse("admin:login"), {"username": usuario, "password": clave})


def _fallar(cliente, usuario, veces):
    return [_entrar(cliente, usuario, CLAVE_MALA).status_code for _ in range(veces)]


def _lineas_del_registro(caplog):
    return [r.getMessage() for r in caplog.records if r.name == NOMBRE_REGISTRO_ACCESOS]


def _cargar_settings_nuevo():
    especificacion = importlib.util.spec_from_file_location("settings_de_prueba", RUTA_SETTINGS)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


# --- bloqueo por intentos fallidos -------------------------------------------------------------


@pytest.mark.django_db
def test_pasado_el_limite_ni_la_clave_correcta_entra(client, persona, clave_buena):
    _fallar(client, persona.username, LIMITE_DE_PRUEBA)

    respuesta = _entrar(client, persona.username, clave_buena)

    assert respuesta.status_code == CODIGO_HTTP_BLOQUEO == 429
    assert MENSAJE_BLOQUEO in respuesta.content.decode()
    assert f"{MINUTOS_DE_BLOQUEO_DE_PRUEBA} minutos" in respuesta.content.decode()
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_al_vencer_el_tiempo_se_desbloquea(client, persona, clave_buena):
    _fallar(client, persona.username, LIMITE_DE_PRUEBA)
    assert _entrar(client, persona.username, clave_buena).status_code == 429

    AccessAttempt.objects.update(
        attempt_time=timezone.now() - timedelta(minutes=MINUTOS_DE_BLOQUEO_DE_PRUEBA + 1)
    )
    respuesta = _entrar(client, persona.username, clave_buena)

    assert respuesta.status_code == 302
    assert "_auth_user_id" in client.session


@pytest.mark.django_db
def test_un_ingreso_correcto_antes_del_limite_reinicia_la_cuenta(client, persona, clave_buena):
    _fallar(client, persona.username, LIMITE_DE_PRUEBA - 1)
    assert _entrar(client, persona.username, clave_buena).status_code == 302
    client.logout()

    codigos = _fallar(client, persona.username, LIMITE_DE_PRUEBA - 1)

    assert 429 not in codigos
    assert _entrar(client, persona.username, clave_buena).status_code == 302


@pytest.mark.django_db
def test_otra_persona_no_queda_bloqueada(client, persona, otra_persona, clave_buena):
    _fallar(client, persona.username, LIMITE_DE_PRUEBA)

    respuesta = _entrar(client, otra_persona.username, clave_buena)

    assert respuesta.status_code == 302


def test_la_configuracion_de_axes_sale_del_entorno(monkeypatch):
    monkeypatch.setenv("PANEL_INTENTOS_FALLIDOS_MAXIMOS", "8")
    monkeypatch.setenv("PANEL_MINUTOS_DE_BLOQUEO", "20")

    modulo = _cargar_settings_nuevo()

    assert modulo.AXES_FAILURE_LIMIT == 8
    assert modulo.AXES_COOLOFF_TIME == timedelta(minutes=20)
    assert modulo.AXES_LOCKOUT_PARAMETERS == [["username", "ip_address"]]
    assert modulo.AXES_RESET_ON_SUCCESS is True


def test_axes_por_defecto_y_sin_confiar_en_proxies(monkeypatch):
    for variable in (
        "PANEL_INTENTOS_FALLIDOS_MAXIMOS",
        "PANEL_MINUTOS_DE_BLOQUEO",
        "PANEL_PROXIES_DELANTE",
    ):
        monkeypatch.delenv(variable, raising=False)

    modulo = _cargar_settings_nuevo()

    assert modulo.AXES_FAILURE_LIMIT == 5
    assert modulo.AXES_COOLOFF_TIME == timedelta(minutes=15)
    assert modulo.AXES_IPWARE_PROXY_COUNT is None
    assert modulo.AUTHENTICATION_BACKENDS[0] == "axes.backends.AxesStandaloneBackend"
    assert modulo.MIDDLEWARE[-1] == "axes.middleware.AxesMiddleware"


def test_con_proxies_delante_axes_mira_la_cabecera_del_proxy(monkeypatch):
    monkeypatch.setenv("PANEL_PROXIES_DELANTE", "1")

    modulo = _cargar_settings_nuevo()

    assert modulo.AXES_IPWARE_PROXY_COUNT == 1
    assert "HTTP_X_FORWARDED_FOR" in modulo.AXES_IPWARE_META_PRECEDENCE_ORDER


# --- contraseñas -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_una_clave_nueva_se_guarda_con_argon2(persona):
    persona.refresh_from_db()

    assert persona.password.startswith("argon2$")


@pytest.mark.django_db
def test_una_clave_pbkdf2_entra_y_pasa_a_argon2(client, persona, clave_buena):
    type(persona).objects.filter(pk=persona.pk).update(
        password=make_password(clave_buena, hasher="pbkdf2_sha256")
    )
    persona.refresh_from_db()
    assert persona.password.startswith("pbkdf2_sha256$")

    respuesta = _entrar(client, persona.username, clave_buena)

    assert respuesta.status_code == 302
    persona.refresh_from_db()
    assert persona.password.startswith("argon2$")


def test_el_largo_minimo_de_la_clave_es_12():
    assert LARGO_MINIMO_CLAVE == 12
    with pytest.raises(ValidationError) as error:
        validate_password("Qz7!mK2#pL9")
    assert "password_too_short" in [e.code for e in error.value.error_list]

    validate_password("Qz7!mK2#pL9x")


# --- sesión ------------------------------------------------------------------------------------


def test_la_sesion_vence_por_inactividad_con_el_valor_por_defecto(monkeypatch):
    monkeypatch.delenv("PANEL_MINUTOS_DE_INACTIVIDAD", raising=False)

    modulo = _cargar_settings_nuevo()

    assert modulo.SESSION_COOKIE_AGE == MINUTOS_DE_INACTIVIDAD_POR_DEFECTO * SEGUNDOS_POR_MINUTO
    assert modulo.SESSION_SAVE_EVERY_REQUEST is True


def test_los_minutos_de_inactividad_salen_del_entorno(monkeypatch):
    monkeypatch.setenv("PANEL_MINUTOS_DE_INACTIVIDAD", "7")

    assert _cargar_settings_nuevo().SESSION_COOKIE_AGE == 7 * SEGUNDOS_POR_MINUTO


@pytest.mark.django_db
def test_una_sesion_vencida_manda_al_acceso(client, persona):
    client.force_login(persona)
    Session.objects.update(expire_date=timezone.now() - timedelta(minutes=1))

    respuesta = client.get(reverse("admin:index"))

    assert respuesta.status_code == 302
    assert "login" in respuesta["Location"]


@pytest.mark.django_db
def test_cada_pedido_renueva_el_plazo_de_la_sesion(client, persona):
    client.force_login(persona)
    pronto = timezone.now() + timedelta(minutes=1)
    Session.objects.update(expire_date=pronto)

    assert client.get(reverse("admin:index")).status_code == 200

    renovada = Session.objects.get().expire_date
    assert renovada > pronto + timedelta(seconds=ajustes.SESSION_COOKIE_AGE / 2)


# --- registro de accesos -----------------------------------------------------------------------


@pytest.mark.django_db
def test_el_ingreso_correcto_y_la_salida_quedan_en_el_registro(
    client, persona, clave_buena, caplog
):
    with caplog.at_level(logging.INFO, logger=NOMBRE_REGISTRO_ACCESOS):
        _entrar(client, persona.username, clave_buena)
        client.logout()

    lineas = _lineas_del_registro(caplog)
    assert any(
        "ingreso correcto" in linea
        and persona.username in linea
        and IP_DEL_CLIENTE_DE_PRUEBA in linea
        for linea in lineas
    )
    assert any("salida" in linea and persona.username in linea for linea in lineas)
    assert clave_buena not in caplog.text


@pytest.mark.django_db
def test_el_ingreso_fallido_queda_en_el_registro_sin_la_clave(client, persona, caplog):
    with caplog.at_level(logging.INFO, logger=NOMBRE_REGISTRO_ACCESOS):
        _entrar(client, persona.username, CLAVE_MALA)

    lineas = _lineas_del_registro(caplog)
    assert any(
        "ingreso fallido" in linea
        and persona.username in linea
        and IP_DEL_CLIENTE_DE_PRUEBA in linea
        for linea in lineas
    )
    assert CLAVE_MALA not in caplog.text
    assert CLAVE_MALA not in " ".join(repr(r.__dict__) for r in caplog.records)


def test_el_registro_de_accesos_sale_por_consola():
    configuracion = ajustes.LOGGING["loggers"][NOMBRE_REGISTRO_ACCESOS]

    assert configuracion["handlers"] == ["consola"]
    assert ajustes.LOGGING["handlers"]["consola"]["class"] == "logging.StreamHandler"
