"""Fixtures de los casos de uso: las de `tests/censo/conftest.py` que estos recorridos necesitan.

Las fixtures de un `conftest.py` solo valen en su carpeta, así que se reexportan con import
explícito. Los datos de cada caso salen de `datos/` (públicos) o se arman sintéticos.
"""

import pytest
from django.core.management import call_command

from apps.censo.models import Especie, ValorCatalogo
from config.constantes.catalogos import CAMPO_ORIGEN
from tests.casos_de_uso.ayudas import RUTA_CAPSULAS, RUTA_SECTORES
from tests.censo.conftest import (  # noqa: F401
    VALORES_COMPLETOS,
    cliente_administrador,
    cliente_editor,
    especie_molle,
    nuevo_arbol,
    punto_dentro,
    ruta_planilla,
    sectores,
    usuario_administrador,
    usuario_editor,
)


@pytest.fixture
def instalacion_base(db):
    """Lo que hace una persona al instalar: sectores y cápsulas, por los comandos."""
    call_command("importar_sectores", str(RUTA_SECTORES), verbosity=0)
    call_command("cargar_capsulas", str(RUTA_CAPSULAS), verbosity=0)


@pytest.fixture
def instalacion_con_origen(instalacion_base):
    """La instalación con el origen de la especie ya puesto: el archivo de cápsulas no lo trae."""
    nativa = ValorCatalogo.objects.get(campo=CAMPO_ORIGEN, valor=VALORES_COMPLETOS[CAMPO_ORIGEN])
    Especie.objects.filter(nombre_cientifico=VALORES_COMPLETOS["nombre_cientifico"]).update(
        origen=nativa
    )
