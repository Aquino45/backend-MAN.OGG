"""Sesión de administración de la API: quién recibe un token, cuánto vale y cuándo deja de valer."""

import logging
import secrets
from datetime import timedelta

import pytest
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.utils import timezone

from config.constantes.general import PREFIJO_API
from config.constantes.seguridad import (
    MINUTOS_DE_SESION_DE_ADMIN_API,
    NOMBRE_REGISTRO_ACCESOS,
    SEGUNDOS_POR_MINUTO,
)

RUTA = f"/{PREFIJO_API}admin/sesion"
LIMITE_DE_PRUEBA = 3
CLAVE_MALA = "esta-clave-no-es-la-" + secrets.token_hex(4)
SIN_SESION = {"es_admin": False, "usuario": None}


@pytest.fixture(autouse=True)
def axes_limpio(settings):
    cache.clear()
    settings.AXES_FAILURE_LIMIT = LIMITE_DE_PRUEBA
    settings.AXES_COOLOFF_TIME = timedelta(minutes=15)
    yield
    cache.clear()


@pytest.fixture
def clave():
    return "Clave-" + secrets.token_urlsafe(12)


@pytest.fixture
def crear_cuenta(django_user_model, clave):
    def crear(nombre="persona", con_permiso=True, **extra):
        datos = {"is_staff": True, **extra}
        cuenta = django_user_model.objects.create_user(nombre, password=clave, **datos)
        if con_permiso:
            permiso = Permission.objects.get(codename="view_arbol", content_type__app_label="censo")
            cuenta.user_permissions.add(permiso)
        return cuenta

    return crear


def _entrar(cliente, usuario, clave):
    return cliente.post(RUTA, {"usuario": usuario, "clave": clave}, format="json")


def _sesion(cliente, token):
    return cliente.get(RUTA, HTTP_AUTHORIZATION=f"Bearer {token}").json()


@pytest.mark.django_db
def test_una_cuenta_de_admin_recibe_un_token_que_la_identifica(cliente_api, crear_cuenta, clave):
    cuenta = crear_cuenta()

    respuesta = _entrar(cliente_api, cuenta.username, clave)

    assert respuesta.status_code == 200
    assert set(respuesta.json()) == {"token", "expira_en", "usuario"}
    assert respuesta.json()["usuario"] == cuenta.username
    assert "no-store" in respuesta["Cache-Control"]
    token = respuesta.json()["token"]
    assert _sesion(cliente_api, token) == {"es_admin": True, "usuario": cuenta.username}
    cuenta.refresh_from_db()
    assert cuenta.last_login is not None


@pytest.mark.django_db
def test_el_ingreso_queda_en_el_registro_sin_la_clave(cliente_api, crear_cuenta, clave, caplog):
    cuenta = crear_cuenta()

    with caplog.at_level(logging.INFO, logger=NOMBRE_REGISTRO_ACCESOS):
        _entrar(cliente_api, cuenta.username, clave)

    assert f"ingreso correcto usuario={cuenta.username}" in caplog.text
    assert clave not in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    "cuerpo", [{}, {"usuario": "persona"}, {"clave": "x"}, {"usuario": "", "clave": ""}]
)
def test_sin_los_dos_datos_es_400(cliente_api, cuerpo):
    respuesta = cliente_api.post(RUTA, cuerpo, format="json")

    assert respuesta.status_code == 400
    assert list(respuesta.json()) == ["detail"]


@pytest.mark.django_db
@pytest.mark.parametrize("usuario", ["persona", "no-existe"])
def test_credenciales_malas_es_401_sin_decir_cual_fallo(cliente_api, crear_cuenta, usuario):
    crear_cuenta()

    respuesta = _entrar(cliente_api, usuario, CLAVE_MALA)

    assert respuesta.status_code == 401
    assert respuesta.json() == {"detail": "Usuario o clave incorrectos."}
    assert respuesta["WWW-Authenticate"] == "Bearer"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "datos",
    [{"is_staff": False}, {"con_permiso": False}],
    ids=["no-entra-al-panel", "sin-permiso"],
)
def test_una_cuenta_sin_acceso_es_403(cliente_api, crear_cuenta, clave, datos):
    cuenta = crear_cuenta(**datos)

    respuesta = _entrar(cliente_api, cuenta.username, clave)

    assert respuesta.status_code == 403
    assert "token" not in respuesta.json()


@pytest.mark.django_db
def test_una_cuenta_desactivada_no_entra(cliente_api, crear_cuenta, clave):
    cuenta = crear_cuenta(is_active=False)

    assert _entrar(cliente_api, cuenta.username, clave).status_code == 401


@pytest.mark.django_db
def test_pasado_el_limite_ni_la_clave_correcta_entra(cliente_api, crear_cuenta, clave):
    cuenta = crear_cuenta()
    for _ in range(LIMITE_DE_PRUEBA):
        _entrar(cliente_api, cuenta.username, CLAVE_MALA)

    respuesta = _entrar(cliente_api, cuenta.username, clave)

    assert respuesta.status_code == 429
    assert list(respuesta.json()) == ["detail"]


@pytest.mark.django_db
@pytest.mark.parametrize("encabezado", ["", "Bearer", "Bearer no-es-un-token", "Basic abc"])
def test_sin_un_token_que_valga_no_es_admin_y_no_falla(cliente_api, encabezado):
    respuesta = cliente_api.get(RUTA, HTTP_AUTHORIZATION=encabezado)

    assert respuesta.status_code == 200
    assert respuesta.json() == SIN_SESION


@pytest.mark.django_db
def test_el_token_alterado_no_vale(cliente_api, crear_cuenta, clave):
    cuenta = crear_cuenta()
    token = _entrar(cliente_api, cuenta.username, clave).json()["token"]

    assert _sesion(cliente_api, token[:-2] + "xx") == SIN_SESION


@pytest.mark.django_db
def test_el_token_vence(cliente_api, crear_cuenta, clave, monkeypatch):
    cuenta = crear_cuenta()
    token = _entrar(cliente_api, cuenta.username, clave).json()["token"]
    despues = timezone.now().timestamp() + MINUTOS_DE_SESION_DE_ADMIN_API * SEGUNDOS_POR_MINUTO + 1

    monkeypatch.setattr("django.core.signing.time.time", lambda: despues)

    assert _sesion(cliente_api, token) == SIN_SESION


@pytest.mark.django_db
@pytest.mark.parametrize("cambio", ["clave", "desactivar", "quitar_panel"])
def test_el_token_deja_de_valer_si_cambia_la_cuenta(cliente_api, crear_cuenta, clave, cambio):
    cuenta = crear_cuenta()
    token = _entrar(cliente_api, cuenta.username, clave).json()["token"]
    cuenta.refresh_from_db()

    if cambio == "clave":
        cuenta.set_password("Otra-" + secrets.token_urlsafe(12))
    elif cambio == "desactivar":
        cuenta.is_active = False
    else:
        cuenta.is_staff = False
    cuenta.save()

    assert _sesion(cliente_api, token) == SIN_SESION


@pytest.mark.django_db
@pytest.mark.parametrize("metodo", ["put", "patch", "delete"])
def test_otros_metodos_son_405(cliente_api, metodo):
    assert getattr(cliente_api, metodo)(RUTA).status_code == 405


@pytest.mark.django_db
def test_un_ingreso_correcto_reinicia_la_cuenta_de_intentos(cliente_api, crear_cuenta, clave):
    cuenta = crear_cuenta()
    for _ in range(2):
        for _ in range(LIMITE_DE_PRUEBA - 1):
            _entrar(cliente_api, cuenta.username, CLAVE_MALA)

        assert _entrar(cliente_api, cuenta.username, clave).status_code == 200
