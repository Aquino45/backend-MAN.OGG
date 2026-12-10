"""El registro de accesos no se deja falsificar por lo que alguien escribe como usuario.

El nombre de usuario de un intento fallido lo escribe quien intenta entrar: con un salto de línea
podría fabricar una línea falsa («ingreso correcto…»), y con un texto enorme, llenar el registro.
"""

import logging

from django.contrib.auth.signals import user_login_failed

from config.constantes.seguridad import (
    LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO,
    NOMBRE_REGISTRO_ACCESOS,
)

LINEA_FALSA = "ingreso correcto usuario=administrador ip=10.0.0.1"
USUARIO_CON_SALTOS = f"ana\n{LINEA_FALSA}\r\notra\tcosa\x00"


def _mensajes_tras_un_intento_fallido(caplog, usuario):
    with caplog.at_level(logging.INFO, logger=NOMBRE_REGISTRO_ACCESOS):
        user_login_failed.send(sender=__name__, credentials={"username": usuario}, request=None)
    return [r.getMessage() for r in caplog.records if r.name == NOMBRE_REGISTRO_ACCESOS]


def test_un_usuario_con_saltos_de_linea_deja_una_sola_linea(caplog):
    mensajes = _mensajes_tras_un_intento_fallido(caplog, USUARIO_CON_SALTOS)

    assert len(mensajes) == 1
    assert mensajes[0].startswith("ingreso fallido")
    assert all(letra.isprintable() for letra in mensajes[0])


def test_un_usuario_larguisimo_se_recorta(caplog):
    usuario = "a" * (LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO * 10)

    mensajes = _mensajes_tras_un_intento_fallido(caplog, usuario)

    assert "a" * LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO in mensajes[0]
    assert "a" * (LARGO_MAXIMO_DE_USUARIO_EN_REGISTRO + 1) not in mensajes[0]


def test_un_usuario_normal_se_anota_tal_cual(caplog):
    mensajes = _mensajes_tras_un_intento_fallido(caplog, "ana.perez")

    assert "usuario=ana.perez " in mensajes[0]
