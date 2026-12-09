"""P-04 · Historial: cada alta, cambio y borrado deja su fila con usuario u origen.

Cubre: RF-11, RF-15, RNF-04, RNF-09

Por el panel, la fila de historial lleva a quien lo hizo y su fecha. Por los importadores y los
comandos no hay sesión: la fila debe decir de dónde vino con `history_user`, con
`history_change_reason` o con el campo `fuente` de la propia fila. Corre en la base de tests.
"""

import json

import pytest
from django.core.management import call_command
from django.db.models import Max
from django.urls import reverse
from django.utils import timezone

from apps.censo.models import Arbol, AyudaCampo, Especie, Sector, ValorCatalogo
from config.constantes.calidad import (
    ESTADO_REGISTRO_EN_REVISION,
    MOTIVO_HISTORIAL_COMPLETAR_EJEMPLO,
    MOTIVO_HISTORIAL_RECALCULO_CALIDAD,
)
from config.constantes.panel import CAMPO_MOTIVO_ELIMINACION
from tests.casos_de_uso.ayudas import (
    RUTA_CAPSULAS,
    RUTA_COMPLETAR,
    RUTA_DEMO,
    RUTA_SECTORES,
    SRID_DEL_WIDGET,
    alta_en_el_panel,
    crear_planilla,
    fila_buena,
    leer_json,
    ruta_de_cambio,
)
from tests.censo import conftest as censo
from tests.censo.conftest import arbol_evaluado
from tests.censo.test_admin import datos_de_ficha

pytestmark = [pytest.mark.persistencia, pytest.mark.django_db]

# Las fixtures del censo, a la vista de este módulo (los `conftest.py` solo valen en su carpeta).
cliente_administrador = censo.cliente_administrador
cliente_editor = censo.cliente_editor
especie_molle = censo.especie_molle
sectores = censo.sectores
usuario_administrador = censo.usuario_administrador
usuario_editor = censo.usuario_editor

CODIGO = "S01-A001"
MOTIVO = "Se registró dos veces por error"
OBSERVACION_NUEVA = "Cambió en la segunda pasada"
SUFIJO_EDITADO = " (editado)"
SIN_ORIGEN = (
    "cargar_capsulas crea y actualiza ayudas y valores del catálogo sin usuario, sin "
    "history_change_reason y sin campo `fuente` en el modelo: la fila de historial no dice de "
    "dónde vino"
)


# --- ayudas ------------------------------------------------------------------------------------


def ultima_fila(modelo):
    """El número de la última fila de historial del modelo (0 si no hay)."""
    return modelo.history.model.objects.aggregate(ultimo=Max("history_id"))["ultimo"] or 0


def filas_desde(modelo, ultimo):
    return list(modelo.history.model.objects.filter(history_id__gt=ultimo).order_by("history_id"))


def origen_de(fila, campo_fuente=None):
    """De dónde dice la fila que vino: usuario, motivo o su `fuente` (None si de ninguno)."""
    if fila.history_user_id is not None:
        return "usuario"
    if fila.history_change_reason:
        return "motivo"
    if campo_fuente and getattr(fila, campo_fuente, None):
        return "fuente"
    return None


def exigir_origen(filas, tipo, campo_fuente=None):
    """Todas las filas son del tipo (`+` o `~`) y dicen de dónde vinieron."""
    assert filas, "el comando no dejó ninguna fila de historial"
    assert {fila.history_type for fila in filas} == {tipo}
    sin_origen = [fila for fila in filas if origen_de(fila, campo_fuente) is None]
    assert not sin_origen, f"{len(sin_origen)} de {len(filas)} filas sin usuario ni origen"


def instalar_sectores():
    call_command("importar_sectores", str(RUTA_SECTORES), verbosity=0)


def mandar_a_la_papelera(cliente, arbol):
    return cliente.post(
        reverse("admin:censo_arbol_delete", args=[arbol.pk]),
        {"post": "yes", CAMPO_MOTIVO_ELIMINACION: MOTIVO},
    )


# --- el panel ----------------------------------------------------------------------------------


def test_el_panel_deja_su_fila_con_usuario_y_fecha_en_cada_paso_de_un_arbol(
    sectores, cliente_administrador, cliente_editor, usuario_administrador, usuario_editor
):
    inicio = timezone.now()
    alta_en_el_panel(cliente_editor, CODIGO)  # alta (Editor)
    arbol = Arbol.objects.get(codigo=CODIGO)
    cambio = {
        "codigo": CODIGO,
        "sector": arbol.sector_id,
        "fuente": arbol.fuente,
        "observaciones": OBSERVACION_NUEVA,
        "ubicacion": arbol.ubicacion.transform(SRID_DEL_WIDGET, clone=True).json,
    }
    cliente_administrador.post(ruta_de_cambio(CODIGO), cambio)  # cambio (Administrador)
    mandar_a_la_papelera(cliente_editor, arbol)  # a la papelera (Editor)
    lista = reverse("admin:censo_arbolenpapelera_changelist")
    seleccion = [arbol.pk]
    cliente_administrador.post(lista, {"action": "restaurar", "_selected_action": seleccion})
    mandar_a_la_papelera(cliente_editor, arbol)  # otra vez a la papelera (Editor)
    cliente_administrador.post(  # eliminar en definitiva (Administrador)
        lista, {"action": "delete_selected", "_selected_action": seleccion, "post": "yes"}
    )
    fin = timezone.now()

    filas = list(Arbol.history.filter(codigo=CODIGO).order_by("history_id"))
    assert [f.history_type for f in filas] == ["+", "~", "~", "~", "~", "-"]
    editor, administrador = usuario_editor, usuario_administrador
    assert [f.history_user for f in filas] == [
        editor, administrador, editor, administrador, editor, administrador
    ]  # fmt: skip
    assert all(inicio <= f.history_date <= fin for f in filas)
    assert [f.history_date for f in filas] == sorted(f.history_date for f in filas)
    assert MOTIVO in filas[2].history_change_reason
    assert not Arbol.todos.filter(codigo=CODIGO).exists()


CATALOGOS_DEL_PANEL = {
    "especie": (
        Especie,
        datos_de_ficha(),
        {"beneficios": "Da sombra y frescor"},
        {"nombre_cientifico": "Schinus molle"},
    ),
    "valorcatalogo": (
        ValorCatalogo,
        {"campo": "estado_general", "valor": "Bueno", "explicacion": "Sano.", "orden": 1,
         "activo": "on"},
        {"explicacion": "Está sano y firme."},
        {"campo": "estado_general", "valor": "Bueno"},
    ),
    "ayudacampo": (
        AyudaCampo,
        {"campo": "codigo", "titulo": "Código", "que_es": "El nombre único.", "orden": 1,
         "activo": "on"},
        {"que_es": "El nombre único del árbol."},
        {"campo": "codigo"},
    ),
}  # fmt: skip


@pytest.mark.parametrize("tabla", CATALOGOS_DEL_PANEL)
def test_el_panel_deja_su_fila_al_crear_cambiar_y_borrar_un_catalogo(
    tabla, cliente_editor, cliente_administrador, usuario_editor, usuario_administrador
):
    modelo, datos, cambio, busqueda = CATALOGOS_DEL_PANEL[tabla]
    antes = ultima_fila(modelo)
    inicio = timezone.now()

    cliente_editor.post(reverse(f"admin:censo_{tabla}_add"), datos)
    pk = modelo.objects.get(**busqueda).pk
    cliente_editor.post(reverse(f"admin:censo_{tabla}_change", args=[pk]), {**datos, **cambio})
    cliente_administrador.post(reverse(f"admin:censo_{tabla}_delete", args=[pk]), {"post": "yes"})
    fin = timezone.now()

    filas = filas_desde(modelo, antes)
    assert [f.history_type for f in filas] == ["+", "~", "-"]
    assert [f.history_user for f in filas] == [
        usuario_editor,
        usuario_editor,
        usuario_administrador,
    ]
    assert all(inicio <= f.history_date <= fin for f in filas)
    assert not modelo.objects.filter(pk=pk).exists()


# --- los importadores y los comandos -----------------------------------------------------------


def test_importar_sectores_deja_su_fila_con_la_fuente_del_sector(db):
    sectores_del_archivo = leer_json(RUTA_SECTORES)["features"]
    antes = ultima_fila(Sector)

    instalar_sectores()
    altas = filas_desde(Sector, antes)
    ultimo = ultima_fila(Sector)
    instalar_sectores()

    assert len(altas) == len(sectores_del_archivo)
    exigir_origen(altas, "+", "fuente")
    exigir_origen(filas_desde(Sector, ultimo), "~", "fuente")


def test_importar_planilla_deja_su_fila_con_la_fuente_de_la_fila(sectores, especie_molle, tmp_path):
    punto = Sector.objects.get(id=1).geom.point_on_surface
    ubicacion = (punto.x, punto.y)
    ruta = tmp_path / "p04.xlsx"
    antes = ultima_fila(Arbol)

    crear_planilla(ruta, [fila_buena(ubicacion, CODIGO, 1)])
    call_command("importar_planilla", str(ruta), verbosity=0)
    altas = filas_desde(Arbol, antes)
    ultimo = ultima_fila(Arbol)
    crear_planilla(ruta, [fila_buena(ubicacion, CODIGO, 1, observaciones=OBSERVACION_NUEVA)])
    call_command("importar_planilla", str(ruta), verbosity=0)

    exigir_origen(altas, "+", "fuente")
    exigir_origen(filas_desde(Arbol, ultimo), "~", "fuente")
    assert Arbol.todos.get(codigo=CODIGO).observaciones == OBSERVACION_NUEVA


def test_cargar_demo_deja_su_fila_con_la_fuente_del_ejemplo(sectores, especie_molle):
    ejemplos = leer_json(RUTA_DEMO)
    antes = ultima_fila(Arbol)

    call_command("cargar_demo", str(RUTA_DEMO), verbosity=0)
    altas = [f for f in filas_desde(Arbol, antes) if f.history_type == "+"]
    ultimo = ultima_fila(Arbol)
    call_command("cargar_demo", str(RUTA_DEMO), verbosity=0)

    assert len(altas) == len(ejemplos)
    exigir_origen(altas, "+", "fuente")
    exigir_origen(filas_desde(Arbol, ultimo), "~", "fuente")


def test_completar_ejemplo_deja_su_motivo_en_cada_cambio(sectores, especie_molle):
    call_command("cargar_demo", str(RUTA_DEMO), verbosity=0)
    antes = ultima_fila(Arbol)

    call_command("completar_ejemplo", str(RUTA_COMPLETAR), verbosity=0)

    cambios = filas_desde(Arbol, antes)
    exigir_origen(cambios, "~")
    assert {f.history_change_reason for f in cambios} == {MOTIVO_HISTORIAL_COMPLETAR_EJEMPLO}


def test_recalcular_calidad_deja_su_motivo_en_cada_cambio(sectores):
    arbol_evaluado(CODIGO, demo=True, brigada=None)
    Arbol.todos.filter(codigo=CODIGO).update(estado_registro=ESTADO_REGISTRO_EN_REVISION)
    antes = ultima_fila(Arbol)

    call_command("recalcular_calidad", verbosity=0)

    cambios = filas_desde(Arbol, antes)
    exigir_origen(cambios, "~")
    assert {f.history_change_reason for f in cambios} == {MOTIVO_HISTORIAL_RECALCULO_CALIDAD}


def capsulas_editadas(destino):
    """Copia de las cápsulas con un texto distinto en cada tabla, para cargar con --actualizar."""
    contenido = leer_json(RUTA_CAPSULAS)
    contenido["ayuda_campos"][0]["que_es"] += SUFIJO_EDITADO
    contenido["valores"][0]["explicacion"] += SUFIJO_EDITADO
    contenido["fichas_especie"][0]["nombre_comun"] += SUFIJO_EDITADO
    destino.write_text(json.dumps(contenido, ensure_ascii=False), encoding="utf-8")
    return destino


sin_origen = pytest.mark.xfail(strict=True, reason=SIN_ORIGEN)
CAPSULAS = [
    pytest.param(Especie, "fuente_ficha", id="especie"),
    pytest.param(AyudaCampo, None, id="ayuda", marks=sin_origen),
    pytest.param(ValorCatalogo, None, id="valor", marks=sin_origen),
]


@pytest.mark.parametrize(("modelo", "campo_fuente"), CAPSULAS)
def test_cargar_capsulas_deja_su_fila_con_origen_al_crear_y_al_actualizar(
    db, modelo, campo_fuente, tmp_path
):
    antes = ultima_fila(modelo)

    call_command("cargar_capsulas", str(RUTA_CAPSULAS), verbosity=0)
    altas = filas_desde(modelo, antes)
    ultimo = ultima_fila(modelo)
    editadas = str(capsulas_editadas(tmp_path / "capsulas.json"))
    call_command("cargar_capsulas", editadas, "--actualizar", verbosity=0)

    assert len(altas) == modelo.objects.count()
    exigir_origen(altas, "+", campo_fuente)
    exigir_origen(filas_desde(modelo, ultimo), "~", campo_fuente)
