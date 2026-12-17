"""Aprobar a mano un árbol en revisión, o enviar a revisión uno publicado, con su constancia."""

import pytest
from django.contrib.auth.models import Permission, User
from django.urls import reverse

from apps.censo.models import Arbol
from apps.censo.servicios.aprobacion_manual import aprobar, enviar_a_revision
from apps.censo.servicios.calidad_registro import aplicar, recalcular_calidad
from apps.censo.servicios.importar_planilla import importar_planilla
from config.constantes.calidad import (
    ESTADO_REGISTRO_EN_REVISION,
    ESTADO_REGISTRO_PUBLICADO,
    PARAMETRO_FILTRO_ESTADO_REGISTRO,
)
from config.constantes.revision_manual import (
    CAMPO_ASUMO_REVISION,
    CAMPO_CONFIRMAR_REVISION,
    CAMPO_MOTIVO_REVISION,
    PLANTILLA_CONFIRMAR_REVISION,
)
from tests.censo.conftest import arbol_de_prueba, cliente_de, crear_planilla, fila

pytestmark = pytest.mark.django_db

MOTIVO_UBICACION = "Falta el dato «Ubicación»"


@pytest.fixture
def editor(usuario_editor):
    return usuario_editor


def _en_revision(codigo="S01-A001", **extra):
    arbol = arbol_de_prueba(codigo, ubicacion=None, **extra)
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    return arbol


def _de_la_bd(arbol):
    return Arbol.todos.get(pk=arbol.pk)


# --- el servicio ------------------------------------------------------------------------------


def test_aprobar_publica_y_guarda_quien_cuando_y_los_motivos(sectores, editor):
    arbol = _en_revision()
    motivos = arbol.motivos_revision

    aprobar(arbol, editor)

    guardado = _de_la_bd(arbol)
    assert guardado.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert guardado.motivos_revision == ""
    assert guardado.motivos_aprobados == motivos and MOTIVO_UBICACION in motivos
    assert guardado.aprobado_por == editor and guardado.aprobado_en is not None


def test_el_historial_dice_quien_aprobo_y_con_que_motivos(sectores, editor):
    arbol = _en_revision()
    motivos = arbol.motivos_revision

    aprobar(arbol, editor)

    registro = _de_la_bd(arbol).history.first()
    assert registro.history_user == editor
    assert registro.history_change_reason.startswith("Aprobado a mano")
    assert registro.aprobado_por == editor and registro.aprobado_en is not None
    assert registro.motivos_aprobados == motivos
    assert registro.estado_registro == ESTADO_REGISTRO_PUBLICADO


def test_solo_se_aprueba_lo_que_esta_en_revision(sectores, editor):
    publicado = arbol_de_prueba("S01-A002")

    with pytest.raises(ValueError, match="no está en revisión"):
        aprobar(publicado, editor)


def test_enviar_a_revision_pide_motivo_y_deja_constancia(sectores, editor):
    arbol = arbol_de_prueba("S01-A002")

    with pytest.raises(ValueError, match="motivo"):
        enviar_a_revision(arbol, editor, "  ")
    enviar_a_revision(arbol, editor, "Parece otra especie")

    guardado = _de_la_bd(arbol)
    assert guardado.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert guardado.motivos_revision == "Revisión manual: Parece otra especie"
    registro = guardado.history.first()
    assert registro.history_user == editor
    assert registro.history_change_reason == "Enviado a revisión a mano"


def test_solo_se_envia_a_revision_lo_que_esta_publicado(sectores, editor):
    with pytest.raises(ValueError, match="no está publicado"):
        enviar_a_revision(_en_revision(), editor, "Motivo")


# --- la regla no pisa la aprobación mientras los datos no cambian ------------------------------


def test_recalcular_calidad_no_devuelve_a_revision_a_un_aprobado(sectores, editor):
    arbol = _en_revision()
    aprobar(arbol, editor)

    reporte = recalcular_calidad()

    guardado = _de_la_bd(arbol)
    assert reporte.cambiaron == 0
    assert guardado.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert guardado.aprobado_por == editor and guardado.motivos_aprobados


def test_un_cambio_de_dato_descarta_la_aprobacion_y_la_regla_decide(sectores, editor):
    arbol = _en_revision()
    aprobar(arbol, editor)
    guardado = _de_la_bd(arbol)
    guardado.altura_total_m = 12

    aplicar(guardado)

    assert guardado.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert MOTIVO_UBICACION in guardado.motivos_revision
    assert guardado.aprobado_en is None and guardado.huella_aprobacion == ""


def test_editar_un_dato_que_la_regla_no_mira_conserva_la_aprobacion(sectores, editor):
    arbol = _en_revision()
    aprobar(arbol, editor)
    guardado = _de_la_bd(arbol)
    guardado.observaciones = "Una nota cualquiera"

    aplicar(guardado)

    assert guardado.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert guardado.aprobado_por == editor


def test_lo_enviado_a_revision_a_mano_sigue_en_revision_tras_recalcular(sectores, editor):
    arbol = arbol_de_prueba("S01-A002")
    enviar_a_revision(arbol, editor, "Revisar en campo")

    recalcular_calidad()

    guardado = _de_la_bd(arbol)
    assert guardado.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert "Revisar en campo" in guardado.motivos_revision


def test_aprobar_lo_enviado_a_mano_lo_publica_y_quita_el_motivo_manual(sectores, editor):
    arbol = arbol_de_prueba("S01-A002")
    enviar_a_revision(arbol, editor, "Revisar en campo")
    aprobar(_de_la_bd(arbol), editor)

    recalcular_calidad()

    guardado = _de_la_bd(arbol)
    assert guardado.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert guardado.motivo_revision_manual == ""
    assert "Revisar en campo" in guardado.motivos_aprobados


# --- una nueva carga de planilla --------------------------------------------------------------


@pytest.mark.usefixtures("especie_molle")
def test_una_nueva_carga_no_devuelve_a_revision_a_un_aprobado_con_los_mismos_datos(
    ruta_planilla, sectores, editor
):
    crear_planilla(ruta_planilla, [fila()])
    importar_planilla(ruta_planilla)
    arbol = Arbol.objects.get(codigo="S01-A001")
    assert arbol.estado_registro == ESTADO_REGISTRO_EN_REVISION
    aprobar(arbol, editor)

    reporte = importar_planilla(ruta_planilla)

    guardado = Arbol.objects.get(codigo="S01-A001")
    assert guardado.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert guardado.aprobado_por == editor and guardado.motivos_aprobados
    assert reporte.publicados == 1


@pytest.mark.usefixtures("especie_molle")
def test_una_carga_con_un_dato_distinto_vuelve_a_evaluar_al_aprobado(
    ruta_planilla, sectores, editor
):
    crear_planilla(ruta_planilla, [fila()])
    importar_planilla(ruta_planilla)
    aprobar(Arbol.objects.get(codigo="S01-A001"), editor)
    crear_planilla(ruta_planilla, [fila(altura_total_m=12)])

    importar_planilla(ruta_planilla)

    guardado = Arbol.objects.get(codigo="S01-A001")
    assert guardado.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert guardado.aprobado_en is None


# --- las acciones del panel -------------------------------------------------------------------


def _ruta():
    return reverse("admin:censo_arbol_changelist")


def _filtro():
    return f"?{PARAMETRO_FILTRO_ESTADO_REGISTRO}={ESTADO_REGISTRO_EN_REVISION}"


def _accion(nombre, pks, **extra):
    return {"action": nombre, "_selected_action": pks, **extra}


def test_aprobar_muestra_primero_la_confirmacion_con_los_conteos(sectores, cliente_editor):
    sin_ubicacion = _en_revision("S01-A001")
    cliente_editor_dato = cliente_editor
    arbol_de_prueba("S01-A002")

    pantalla = cliente_editor_dato.post(
        _ruta() + _filtro(), _accion("aprobar_y_sacar_de_revision", [sin_ubicacion.pk])
    )

    assert PLANTILLA_CONFIRMAR_REVISION in [t.name for t in pantalla.templates]
    assert pantalla.context["total"] == 1 and pantalla.context["con_motivos"] == 1
    assert pantalla.context["omitidos"] == 0
    assert _de_la_bd(sin_ubicacion).estado_registro == ESTADO_REGISTRO_EN_REVISION


def test_la_confirmacion_de_aprobar_trae_boton_cancelar_csrf_y_los_ids(sectores, cliente_editor):
    arbol = _en_revision()

    pantalla = cliente_editor.post(
        _ruta() + _filtro(),
        _accion("aprobar_y_sacar_de_revision", [arbol.pk], select_across="0"),
    )

    html = pantalla.content.decode()
    assert pantalla.status_code == 200
    _verificar_formulario_de_confirmacion(html, arbol.pk, "aprobar_y_sacar_de_revision")
    assert ">\n        Aprobar\n      </button>" in html
    assert 'type="checkbox" name="asumo_revision_manual"' in html
    assert 'x-bind:disabled="!asumo"' in html


def test_la_confirmacion_de_enviar_trae_boton_cancelar_csrf_y_los_ids(sectores, cliente_editor):
    arbol = arbol_de_prueba("S01-A001")

    pantalla = cliente_editor.post(_ruta(), _accion("enviar_a_revision", [arbol.pk]))

    html = pantalla.content.decode()
    _verificar_formulario_de_confirmacion(html, arbol.pk, "enviar_a_revision")
    assert "Enviar a revisión\n      </button>" in html
    assert f'name="{CAMPO_MOTIVO_REVISION}"' in html


def _verificar_formulario_de_confirmacion(html, pk, accion):
    """El formulario trae lo que hace falta para confirmar: botón, cancelar, CSRF, acción e ids."""
    assert '<button type="submit" data-boton="confirmar"' in html
    assert 'data-boton="cancelar"' in html and ">\n        Cancelar\n      </a>" in html
    assert 'name="csrfmiddlewaretoken"' in html
    assert f'name="action" value="{accion}"' in html
    assert f'name="_selected_action" value="{pk}"' in html
    assert 'name="select_across"' in html and f'name="{CAMPO_CONFIRMAR_REVISION}"' in html
    assert reverse("admin:censo_arbol_changelist") in html


def test_aprobar_sin_marcar_la_casilla_no_hace_nada(sectores, cliente_editor):
    arbol = _en_revision()
    datos = _accion("aprobar_y_sacar_de_revision", [arbol.pk], **{CAMPO_CONFIRMAR_REVISION: "1"})

    respuesta = cliente_editor.post(_ruta() + _filtro(), datos)

    assert respuesta.status_code == 200 and respuesta.context["error"]
    assert _de_la_bd(arbol).estado_registro == ESTADO_REGISTRO_EN_REVISION


def test_aprobar_confirmado_publica_con_el_usuario_y_omite_los_publicados(
    sectores, cliente_editor, usuario_editor
):
    en_revision, publicado = _en_revision("S01-A001"), arbol_de_prueba("S01-A002")
    datos = _accion(
        "aprobar_y_sacar_de_revision",
        [en_revision.pk, publicado.pk],
        **{CAMPO_CONFIRMAR_REVISION: "1", CAMPO_ASUMO_REVISION: "1"},
    )

    respuesta = cliente_editor.post(_ruta(), datos, follow=True)

    aprobado = _de_la_bd(en_revision)
    assert aprobado.estado_registro == ESTADO_REGISTRO_PUBLICADO
    assert aprobado.aprobado_por == usuario_editor
    assert _de_la_bd(publicado).aprobado_en is None
    avisos = [str(m) for m in respuesta.context["messages"]]
    assert any("1 árbol(es) aprobado(s)" in a for a in avisos)
    assert any("omitido" in a for a in avisos)


def test_aprobar_con_seleccionar_todos_los_resultados_toma_todo_el_filtro(sectores, cliente_editor):
    uno, dos = _en_revision("S01-A001"), _en_revision("S01-A002")
    arbol_de_prueba("S01-A003")
    datos = _accion(
        "aprobar_y_sacar_de_revision",
        [uno.pk],
        select_across="1",
        **{CAMPO_CONFIRMAR_REVISION: "1", CAMPO_ASUMO_REVISION: "1"},
    )

    cliente_editor.post(_ruta() + _filtro(), datos)

    assert {_de_la_bd(a).estado_registro for a in (uno, dos)} == {ESTADO_REGISTRO_PUBLICADO}


def test_enviar_a_revision_exige_motivo_y_solo_toma_publicados(sectores, cliente_editor):
    publicado, en_revision = arbol_de_prueba("S01-A001"), _en_revision("S01-A002")
    base = _accion("enviar_a_revision", [publicado.pk, en_revision.pk])

    sin_motivo = cliente_editor.post(_ruta(), {**base, CAMPO_CONFIRMAR_REVISION: "1"})
    cliente_editor.post(
        _ruta(), {**base, CAMPO_CONFIRMAR_REVISION: "1", CAMPO_MOTIVO_REVISION: "Revisar"}
    )

    assert sin_motivo.status_code == 200
    enviado = _de_la_bd(publicado)
    assert enviado.estado_registro == ESTADO_REGISTRO_EN_REVISION
    assert "Revisar" in enviado.motivos_revision
    assert _de_la_bd(en_revision).motivo_revision_manual == ""


def test_sin_permiso_de_cambiar_no_se_ofrecen_ni_funcionan(sectores):
    arbol = _en_revision()
    lector = User.objects.create_user("lector-prueba", password="clave-de-prueba-1234")
    lector.is_staff = True
    lector.save()
    lector.user_permissions.add(Permission.objects.get(codename="view_arbol"))
    cliente = cliente_de(lector)
    datos = _accion(
        "aprobar_y_sacar_de_revision",
        [arbol.pk],
        **{CAMPO_CONFIRMAR_REVISION: "1", CAMPO_ASUMO_REVISION: "1"},
    )

    pagina = cliente.get(_ruta())
    cliente.post(_ruta(), datos)

    formulario = pagina.context["action_form"]
    opciones = dict(formulario.fields["action"].choices) if formulario else {}
    assert "aprobar_y_sacar_de_revision" not in opciones and "enviar_a_revision" not in opciones
    assert _de_la_bd(arbol).estado_registro == ESTADO_REGISTRO_EN_REVISION


def test_el_formulario_del_arbol_muestra_quien_aprobo_y_los_motivos(
    sectores, cliente_editor, usuario_editor
):
    arbol = _en_revision()
    aprobar(arbol, usuario_editor)

    pagina = cliente_editor.get(reverse("admin:censo_arbol_change", args=[arbol.pk]))

    html = pagina.content.decode()
    assert "Aprobado a mano por editor-prueba" in html and "Ubicación" in html
