"""BE-042: «Marcar / desmarcar todos» en «Revisar registros con problemas».

El cliente de pruebas no ejecuta JavaScript: aquí se prueba el HTML que entrega la plantilla y que
el servidor mantiene la regla de un solo registro conservado por código aunque se marquen todos.
"""

import re

import pytest

from apps.censo.models import Arbol
from apps.censo.servicios.lote_carga import filas_con_problema
from config.constantes.carga import PREFIJO_CONSERVAR_CARGA, TEXTOS_CARGA_PLANILLA
from tests.censo.test_carga_planilla import (
    cargar,
    fila_del_lote,
    planilla_mixta,
    texto,
    url,
)

pytestmark = pytest.mark.usefixtures("especie_molle")

CLAVES_NUEVAS = [
    "etiqueta_marcar_todos",
    "formato_contador_marcados",
    "formato_anuncio_marcados",
    "formato_aviso_repetidos",
]


@pytest.fixture
def punto(punto_dentro):
    return punto_dentro


@pytest.fixture
def lote(cliente_administrador, tmp_path, punto):
    return cargar(cliente_administrador, tmp_path, planilla_mixta(punto))


@pytest.fixture
def cuerpo(lote, cliente_administrador):
    return texto(cliente_administrador.get(url("revisar", lote)))


def test_los_textos_nuevos_viven_en_las_constantes():
    for clave in CLAVES_NUEVAS:
        assert TEXTOS_CARGA_PLANILLA[clave].strip()


def test_la_pantalla_trae_la_casilla_maestra_con_su_etiqueta(cuerpo):
    maestra = re.search(r'<input[^>]*id="marcar-todos"[^>]*>', cuerpo)

    assert maestra is not None
    assert 'type="checkbox"' in maestra.group(0)
    assert "name=" not in maestra.group(0)  # no se envía con el formulario
    assert 'for="marcar-todos"' in cuerpo
    assert TEXTOS_CARGA_PLANILLA["etiqueta_marcar_todos"] in cuerpo


def test_la_casilla_maestra_va_antes_de_la_tabla_y_dentro_del_formulario(cuerpo):
    formulario = cuerpo.index('<form method="post">')
    assert formulario < cuerpo.index('id="marcar-todos"') < cuerpo.index("<table>")


def test_el_contador_y_el_aviso_son_regiones_aria_live(lote, cuerpo):
    contador = re.search(r'<[^>]*id="contador-marcados"[^>]*>', cuerpo).group(0)
    anuncio = re.search(r'<[^>]*id="anuncio-marcados"[^>]*>', cuerpo).group(0)

    assert 'aria-live="polite"' in contador + anuncio
    assert 'aria-live="polite"' in anuncio
    total = len(list(filas_con_problema(lote)))
    assert f"0 de {total} marcados" in cuerpo  # ninguno marcado al abrir


def test_la_maestra_y_el_contador_nacen_ocultos_para_que_sin_js_el_formulario_siga_igual(cuerpo):
    bloque = re.search(r'<div[^>]*id="marcar-todos-bloque"[^>]*>', cuerpo).group(0)

    assert " hidden" in bloque
    assert "<script" in cuerpo
    assert "removeAttribute('hidden')" in cuerpo or "hidden = false" in cuerpo


def test_las_plantillas_de_texto_llegan_al_script_por_atributos_data(cuerpo):
    bloque = re.search(r'<div[^>]*id="marcar-todos-bloque"[^>]*>', cuerpo).group(0)

    assert 'data-formato-contador="{marcados} de {total} marcados"' in bloque
    assert 'data-formato-anuncio="{marcados} registros marcados"' in bloque
    assert "data-formato-repetidos=" in bloque and "{repetidos}" in bloque


def test_cada_casilla_conservar_trae_el_codigo_para_agrupar_los_repetidos(lote, cuerpo):
    for fila in filas_con_problema(lote):
        etiqueta = f'name="{PREFIJO_CONSERVAR_CARGA}{fila.pk}"'
        entrada = re.search(rf"<input[^>]*{re.escape(etiqueta)}[^>]*>", cuerpo).group(0)
        assert f'data-codigo="{fila.codigo}"' in entrada
        assert " checked" not in entrada


def test_el_primero_de_cada_codigo_repetido_es_el_de_menor_fila_y_va_primero_en_la_tabla(
    lote, cuerpo
):
    primera = fila_del_lote(lote, "S01-A005", 0)
    segunda = fila_del_lote(lote, "S01-A005", 1)

    assert primera.numero_fila < segunda.numero_fila
    assert cuerpo.index(f'{PREFIJO_CONSERVAR_CARGA}{primera.pk}"') < cuerpo.index(
        f'{PREFIJO_CONSERVAR_CARGA}{segunda.pk}"'
    )


def test_el_servidor_rechaza_marcar_todos_aunque_haya_repetidos(lote, cliente_administrador):
    todos = {f"{PREFIJO_CONSERVAR_CARGA}{f.pk}": "on" for f in filas_con_problema(lote)}

    respuesta = cliente_administrador.post(url("revisar", lote), todos)

    assert respuesta.status_code == 200
    assert "Conserva solo un registro del código S01-A005" in texto(respuesta)
    assert not Arbol.todos.filter(codigo="S01-A005").exists()


def test_marcar_todos_con_solo_el_primero_de_cada_grupo_se_guarda(lote, cliente_administrador):
    primeras = {}
    for fila in filas_con_problema(lote):
        primeras.setdefault(fila.codigo, fila)
    datos = {f"{PREFIJO_CONSERVAR_CARGA}{f.pk}": "on" for f in primeras.values()}

    cliente_administrador.post(url("revisar", lote), datos)

    assert Arbol.todos.filter(codigo="S01-A005").count() == 1
    assert Arbol.todos.get(codigo="S01-A005").observaciones != "Otro molle"
