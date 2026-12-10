"""Chequeo propio de despliegue: el panel no debe estar en la ruta por defecto."""

from django.core.checks import Warning as Aviso
from django.core.checks.registry import registry

from apps.core import chequeos
from config.constantes.seguridad import ID_CHEQUEO_RUTA_ADMIN, RUTA_ADMIN_POR_DEFECTO


def test_ruta_por_defecto_da_un_aviso(settings):
    settings.ADMIN_RUTA = RUTA_ADMIN_POR_DEFECTO

    avisos = chequeos.avisar_ruta_de_admin_por_defecto(None)

    assert len(avisos) == 1
    assert isinstance(avisos[0], Aviso)
    assert avisos[0].id == ID_CHEQUEO_RUTA_ADMIN


def test_ruta_propia_no_da_avisos(settings):
    settings.ADMIN_RUTA = "panel-propio/"

    assert chequeos.avisar_ruta_de_admin_por_defecto(None) == []


def test_el_chequeo_esta_registrado_solo_para_el_despliegue():
    assert chequeos.avisar_ruta_de_admin_por_defecto in registry.deployment_checks
    assert chequeos.avisar_ruta_de_admin_por_defecto not in registry.registered_checks
