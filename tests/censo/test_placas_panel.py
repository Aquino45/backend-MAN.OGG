"""«Placas QR» en el panel: quién la ve y cómo pasa la sesión al generador del sitio."""

from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth.models import Permission, User
from django.test import Client
from django.urls import reverse

from apps.core.sesion_admin import usuario_del_token
from config.constantes.panel import RUTA_DE_PLACAS_EN_EL_SITIO

URL_SITIO = "https://sitio.prueba.invalid/censo"
CLAVE_PRUEBA = "una-clave-larga-de-prueba"


@pytest.fixture(autouse=True)
def con_sitio(settings):
    settings.URL_SITIO = URL_SITIO


def cliente_de(usuario):
    cliente = Client()
    cliente.force_login(usuario, backend="django.contrib.auth.backends.ModelBackend")
    return cliente


@pytest.fixture
def lector(db):
    """Cuenta del panel que solo puede ver árboles."""
    usuario = User.objects.create_user("lector-placas", password=CLAVE_PRUEBA, is_staff=True)
    usuario.user_permissions.add(Permission.objects.get(codename="view_arbol"))
    return usuario


@pytest.fixture
def sin_permiso(db):
    return User.objects.create_user("sin-arboles", password=CLAVE_PRUEBA, is_staff=True)


def ruta_de_la_seccion():
    return reverse("admin:censo_placasqr_changelist")


def indice(cliente):
    return cliente.get(reverse("admin:index")).content.decode()


def test_quien_puede_ver_arboles_ve_la_seccion_en_el_panel(lector):
    html = indice(cliente_de(lector))

    assert ruta_de_la_seccion() in html
    assert "Placas QR" in html


def test_sin_permiso_de_ver_arboles_no_la_ve_y_la_ruta_da_403(sin_permiso):
    cliente = cliente_de(sin_permiso)

    assert ruta_de_la_seccion() not in indice(cliente)
    assert cliente.get(ruta_de_la_seccion()).status_code == 403


def test_sin_url_del_sitio_la_seccion_no_existe(lector, settings):
    settings.URL_SITIO = ""
    cliente = cliente_de(lector)

    assert ruta_de_la_seccion() not in indice(cliente)
    assert cliente.get(ruta_de_la_seccion()).status_code == 403


def test_sin_sesion_pide_el_login_del_panel(db):
    respuesta = Client().get(ruta_de_la_seccion())

    assert respuesta.status_code == 302
    assert respuesta.url.startswith(reverse("admin:login"))


def test_entrar_redirige_al_generador_con_el_token_en_el_fragmento(lector):
    respuesta = cliente_de(lector).get(ruta_de_la_seccion())

    destino = urlsplit(respuesta.url)
    datos = parse_qs(destino.fragment)
    assert respuesta.status_code == 302
    assert destino._replace(fragment="").geturl() == URL_SITIO + RUTA_DE_PLACAS_EN_EL_SITIO
    assert destino.query == ""
    assert usuario_del_token(datos["token"][0]) == lector
    assert datos["usuario"] == [lector.username]
    assert datos["expira_en"][0].endswith("+00:00")
    assert "no-store" in respuesta.headers["Cache-Control"]


def test_el_token_entregado_abre_el_listado_de_administracion(lector, sectores):
    respuesta = cliente_de(lector).get(ruta_de_la_seccion())
    token = parse_qs(urlsplit(respuesta.url).fragment)["token"][0]
    ruta = "/api/v1/admin/sectores/1/arboles"

    listado = Client().get(ruta, headers={"Authorization": f"Bearer {token}"})

    assert listado.status_code == 200


def test_la_seccion_no_abre_fichas_de_arboles(lector):
    """El modelo es un proxy del árbol: solo existe la entrada, sin pantallas de registro."""
    cliente = cliente_de(lector)

    respuesta = cliente.get(f"{ruta_de_la_seccion()}1/change/")

    assert respuesta.status_code in (302, 404)
    assert "token=" not in respuesta.headers.get("Location", "")
