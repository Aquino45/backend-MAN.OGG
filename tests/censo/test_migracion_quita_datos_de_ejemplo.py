"""Migración 0016: quita el campo `demo`, su permiso y su ayuda sin tocar los árboles de campo.

Se ejerce de verdad: se vuelve al estado 0015 dentro de la transacción del test, se crean datos con
el esquema viejo, se migra a 0016 y se mira el resultado. Todo se deshace al terminar.
"""

import pytest
from django.contrib.gis.geos import Polygon
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from config.constantes.general import SRID_UTM_CENSO
from config.constantes.permisos import NOMBRE_ROL_ADMINISTRADOR

ANTES = [("censo", "0015_textos_del_panel")]
DESPUES = [("censo", "0016_quita_datos_de_ejemplo")]
FUENTE = "Prueba de la migración"
PERMISO_VIEJO = "cambiar_demo"


def _migrar_a(objetivo):
    ejecutor = MigrationExecutor(connection)
    ejecutor.migrate(objetivo)
    return MigrationExecutor(connection).loader.project_state(objetivo).apps


def _modo_inmediato():
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.fixture
def esquema_viejo(db):
    """Las apps del estado 0015; al terminar, el esquema vuelve al último estado."""
    _modo_inmediato()
    apps_viejas = _migrar_a(ANTES)
    yield apps_viejas
    _modo_inmediato()
    _migrar_a(MigrationExecutor(connection).loader.graph.leaf_nodes())


def _arbol_viejo(apps_viejas, codigo, **extra):
    Sector = apps_viejas.get_model("censo", "Sector")
    Arbol = apps_viejas.get_model("censo", "Arbol")
    cuadrado = Polygon.from_bbox((300000, 8673000, 300100, 8673100))
    cuadrado.srid = SRID_UTM_CENSO
    sector, _ = Sector.objects.get_or_create(
        id=1, defaults={"nombre": "Sector 1", "geom": cuadrado, "fuente": FUENTE}
    )
    return Arbol.objects.create(codigo=codigo, sector=sector, fuente=FUENTE, **extra)


def _columnas_de_arbol():
    with connection.cursor() as cursor:
        descripcion = connection.introspection.get_table_description(cursor, "censo_arbol")
    return {columna.name for columna in descripcion}


def test_se_detiene_si_queda_un_arbol_de_ejemplo_y_no_borra_nada(esquema_viejo):
    _arbol_viejo(esquema_viejo, "S01-A001")
    ejemplo = _arbol_viejo(esquema_viejo, "S02-D001", demo=True)

    with pytest.raises(RuntimeError, match="demo=true"):
        _migrar_a(DESPUES)

    Arbol = esquema_viejo.get_model("censo", "Arbol")
    assert "demo" in _columnas_de_arbol()
    assert Arbol.objects.count() == 2
    ejemplo.delete()


def test_tambien_se_detiene_con_un_ejemplo_en_la_papelera(esquema_viejo):
    ejemplo = _arbol_viejo(esquema_viejo, "S02-D001", demo=True, eliminado_en="2026-10-01T00:00Z")

    with pytest.raises(RuntimeError, match="1 árboles con demo=true"):
        _migrar_a(DESPUES)

    ejemplo.delete()


def test_sin_ejemplos_quita_el_campo_el_permiso_y_la_ayuda_y_deja_los_arboles(esquema_viejo):
    arbol = _arbol_viejo(esquema_viejo, "S01-A001", co2_almacenado_kg=10, co2_simulado=True)
    ContentType = esquema_viejo.get_model("contenttypes", "ContentType")
    Permission = esquema_viejo.get_model("auth", "Permission")
    Group = esquema_viejo.get_model("auth", "Group")
    tipo = ContentType.objects.get(app_label="censo", model="arbol")
    permiso = Permission.objects.create(
        content_type=tipo, codename=PERMISO_VIEJO, name="Puede cambiar la marca demo"
    )
    Group.objects.get(name=NOMBRE_ROL_ADMINISTRADOR).permissions.add(permiso)
    esquema_viejo.get_model("censo", "AyudaCampo").objects.create(
        campo="demo", titulo="Dato de ejemplo", que_es="Texto"
    )

    apps_nuevas = _migrar_a(DESPUES)

    assert "demo" not in _columnas_de_arbol()
    Arbol = apps_nuevas.get_model("censo", "Arbol")
    guardado = Arbol.objects.get(pk=arbol.pk)
    assert (guardado.codigo, guardado.co2_simulado) == ("S01-A001", True)
    assert (
        not apps_nuevas.get_model("auth", "Permission")
        .objects.filter(codename=PERMISO_VIEJO)
        .exists()
    )
    assert not apps_nuevas.get_model("censo", "AyudaCampo").objects.filter(campo="demo").exists()
    assert "arbol_demo_con_co2_es_simulado" not in {c.name for c in Arbol._meta.constraints}


def test_la_reversa_devuelve_la_columna_sin_marcar_nada(esquema_viejo):
    _arbol_viejo(esquema_viejo, "S01-A001")
    _migrar_a(DESPUES)

    apps_viejas = _migrar_a(ANTES)

    assert "demo" in _columnas_de_arbol()
    assert apps_viejas.get_model("censo", "Arbol").objects.get().demo is False
