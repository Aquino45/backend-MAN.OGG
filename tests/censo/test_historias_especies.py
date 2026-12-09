"""BE-032b: historia y datos curiosos de la especie, su regla de publicación y su carga."""

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.censo.models import Arbol, Especie
from apps.censo.selectores import arbol_por_codigo
from apps.censo.servicios.capsulas import buscar_ficha
from tests.censo.conftest import arbol_de_prueba

RUTA_HISTORIAS = Path(__file__).resolve().parents[2] / "datos" / "especies" / "historias-v0.json"
FUENTE = "Fuente de prueba — https://ejemplo.org/fuente"


def ficha_de_archivo(**extra):
    ficha = {
        "nombre_cientifico": "Especie probatoria",
        "nombre_comun": "Probatoria",
        "historia": "Una historia de prueba.",
        "datos_curiosos": ["Primer dato.", "Segundo dato."],
        "fuentes": [FUENTE],
        "confianza": "alta",
        "provisional": False,
        "publicada": True,
        "notas_revision": ["Aviso interno que no se publica."],
    }
    ficha.update(extra)
    return ficha


def escribir(tmp_path, *fichas):
    ruta = tmp_path / "historias.json"
    ruta.write_text(
        json.dumps(
            {"version": "0", "estado": "prueba", "fuente": "prueba", "fichas": list(fichas)}
        ),
        encoding="utf-8",
    )
    return str(ruta)


def cargar(ruta, *opciones):
    salida = StringIO()
    call_command("cargar_historias_especies", ruta, *opciones, stdout=salida)
    return salida.getvalue()


def especie_publicable(**extra):
    datos = {
        "nombre_cientifico": "Schinus molle",
        "nombre_comun": "Molle",
        "historia": "Historia.",
        "fuente_ficha": FUENTE,
        "ficha_publicada": True,
    }
    datos.update(extra)
    return Especie(**datos)


# --- la regla de publicación ----------------------------------------------------------------


def test_una_ficha_publicada_puede_tener_solo_historia_sin_beneficios(db):
    especie = especie_publicable()
    especie.full_clean()
    especie.save()
    assert Especie.objects.get().ficha_publicada is True


@pytest.mark.parametrize("campo", ["historia", "datos_curiosos"])
def test_una_ficha_publicada_acepta_cualquiera_de_los_tres_textos(db, campo):
    textos = {"historia": None, "datos_curiosos": ""} | {campo: "Un texto."}
    especie = especie_publicable(**textos)
    especie.full_clean()


def test_una_ficha_publicada_sin_ningun_texto_no_vale(db):
    especie = especie_publicable(historia=None)
    with pytest.raises(ValidationError) as error:
        especie.full_clean()
    assert "ficha_publicada" in error.value.message_dict
    with pytest.raises(IntegrityError), transaction.atomic():
        especie.save()


def test_una_ficha_publicada_sin_fuente_o_sin_nombre_comun_no_vale(db):
    for cambio in ({"fuente_ficha": ""}, {"nombre_comun": None}):
        with pytest.raises(ValidationError):
            especie_publicable(**cambio).full_clean()


def test_confianza_baja_publicada_exige_la_marca_explicita(db):
    sin_marca = especie_publicable(confianza_ficha="baja")
    with pytest.raises(ValidationError) as error:
        sin_marca.full_clean()
    assert "publicacion_provisional" in error.value.message_dict
    with pytest.raises(IntegrityError), transaction.atomic():
        sin_marca.save()


def test_confianza_baja_con_la_marca_se_publica_a_proposito(db):
    con_marca = especie_publicable(confianza_ficha="baja", publicacion_provisional=True)
    con_marca.full_clean()
    con_marca.save()
    assert Especie.objects.get().ficha_publicada is True


def test_confianza_baja_sin_publicar_no_necesita_marca(db):
    especie_publicable(confianza_ficha="baja", ficha_publicada=False).full_clean()


def test_las_confianzas_media_y_alta_se_publican_sin_marca(db):
    for confianza in ("media", "alta", None):
        especie_publicable(confianza_ficha=confianza).full_clean()


def test_una_confianza_desconocida_no_vale(db):
    with pytest.raises(ValidationError):
        especie_publicable(confianza_ficha="regular").full_clean()


def test_los_textos_vacios_van_como_null(db):
    especie = especie_publicable(historia="   ")
    especie.ficha_publicada = False
    especie.full_clean()
    assert especie.historia is None


# --- la API ---------------------------------------------------------------------------------


def test_la_ficha_de_la_api_trae_historia_y_datos_curiosos_pero_no_las_notas(sectores):
    arbol = arbol_de_prueba()
    especie = arbol.especie
    especie.historia = "Historia de la especie."
    especie.datos_curiosos = "Primero.\n\n Segundo. \n"
    especie.beneficios = ""
    especie.fuente_ficha = FUENTE
    especie.confianza_ficha = "media"
    especie.notas_revision = "Esto es interno."
    especie.ficha_publicada = True
    especie.save()

    ficha = buscar_ficha(arbol)

    assert ficha["historia"] == "Historia de la especie."
    assert ficha["datos_curiosos"] == ["Primero.", "Segundo."]
    assert ficha["beneficios"] == []
    assert set(ficha) == {
        "nombre_cientifico",
        "nombre_comun",
        "beneficios",
        "dato_curioso",
        "cuidados",
        "fuente",
        "historia",
        "datos_curiosos",
    }
    assert arbol_por_codigo(arbol.codigo).ficha_especie == ficha


def test_sin_historia_la_ficha_trae_null_y_lista_vacia(sectores):
    arbol = arbol_de_prueba()
    especie = arbol.especie
    especie.beneficios = "Da sombra"
    especie.fuente_ficha = FUENTE
    especie.ficha_publicada = True
    especie.save()

    ficha = buscar_ficha(arbol)

    assert ficha["historia"] is None
    assert ficha["datos_curiosos"] == []


def test_sin_ficha_publicada_no_hay_historia_en_la_api(sectores):
    arbol = arbol_de_prueba()
    especie = arbol.especie
    especie.historia = "Historia"
    especie.save()
    assert buscar_ficha(arbol) is None


# --- el panel -------------------------------------------------------------------------------


def datos_del_panel(**extra):
    datos = {
        "nombre_cientifico": "Schinus molle",
        "nombre_comun": "Molle",
        "alias": "",
        "historia": "Historia editada en el panel.",
        "datos_curiosos": "Uno\nDos",
        "fuente_ficha": FUENTE,
        "confianza_ficha": "baja",
        "notas_revision": "Nota interna",
        "revisada": "on",
    }
    datos.update(extra)
    return datos


def test_el_editor_cambia_historia_datos_confianza_y_notas_en_el_panel(db, cliente_editor):
    respuesta = cliente_editor.post(reverse("admin:censo_especie_add"), datos_del_panel())

    assert respuesta.status_code == 302
    especie = Especie.objects.get()
    assert especie.historia == "Historia editada en el panel."
    assert especie.datos_curiosos == "Uno\nDos"
    assert (especie.confianza_ficha, especie.notas_revision) == ("baja", "Nota interna")


def test_el_panel_no_publica_confianza_baja_sin_la_marca(db, cliente_editor):
    datos = datos_del_panel(ficha_publicada="on")
    assert cliente_editor.post(reverse("admin:censo_especie_add"), datos).status_code == 200
    assert Especie.objects.count() == 0

    datos["publicacion_provisional"] = "on"
    assert cliente_editor.post(reverse("admin:censo_especie_add"), datos).status_code == 302
    assert Especie.objects.get().ficha_publicada is True


# --- el comando: archivo ---------------------------------------------------------------------


def test_el_comando_crea_la_especie_con_su_ficha_publicada(db, tmp_path):
    cargar(escribir(tmp_path, ficha_de_archivo()))

    especie = Especie.objects.get()
    assert especie.historia == "Una historia de prueba."
    assert especie.datos_curiosos == "Primer dato.\nSegundo dato."
    assert especie.fuente_ficha == FUENTE
    assert especie.confianza_ficha == "alta"
    assert especie.notas_revision == "Aviso interno que no se publica."
    assert especie.ficha_publicada is True
    assert especie.publicacion_provisional is False


def test_una_ficha_provisional_queda_baja_publicada_y_con_la_marca(db, tmp_path):
    cargar(escribir(tmp_path, ficha_de_archivo(confianza="baja", provisional=True)))

    especie = Especie.objects.get()
    assert (especie.confianza_ficha, especie.ficha_publicada) == ("baja", True)
    assert especie.publicacion_provisional is True
    assert especie.revisada is False


def test_una_ficha_baja_sin_marca_en_el_archivo_se_rechaza_si_se_publica(db, tmp_path):
    ruta = escribir(tmp_path, ficha_de_archivo(confianza="baja", provisional=False))
    with pytest.raises(CommandError, match="provisional"):
        cargar(ruta)
    assert Especie.objects.count() == 0


def test_el_modo_seco_no_guarda_nada(db, tmp_path):
    salida = cargar(escribir(tmp_path, ficha_de_archivo()), "--seco")
    assert Especie.objects.count() == 0
    assert "1 creadas" in salida


def test_cargar_dos_veces_no_cambia_nada_y_no_pisa_lo_editado(db, tmp_path):
    ruta = escribir(tmp_path, ficha_de_archivo())
    cargar(ruta)
    Especie.objects.update(historia="Editada a mano", ficha_publicada=False)

    salida = cargar(ruta)

    especie = Especie.objects.get()
    assert (especie.historia, especie.ficha_publicada) == ("Editada a mano", False)
    assert "0 creadas, 0 actualizadas" in salida


def test_con_actualizar_se_sobrescriben_los_textos_pero_no_lo_publicado(db, tmp_path):
    ruta = escribir(tmp_path, ficha_de_archivo())
    cargar(ruta)
    Especie.objects.update(historia="Editada a mano", ficha_publicada=False)

    cargar(ruta, "--actualizar")

    especie = Especie.objects.get()
    assert especie.historia == "Una historia de prueba."
    assert especie.ficha_publicada is False


def test_una_especie_existente_sin_historia_la_recibe_y_conserva_lo_suyo(db, tmp_path):
    Especie.objects.create(
        nombre_cientifico="Especie probatoria",
        nombre_comun="Probatoria",
        beneficios="Da sombra",
        fuente_ficha="Fuente anterior",
    )

    cargar(escribir(tmp_path, ficha_de_archivo()))

    especie = Especie.objects.get()
    assert especie.historia == "Una historia de prueba."
    assert especie.beneficios == "Da sombra"
    assert especie.fuente_ficha.splitlines() == ["Fuente anterior", FUENTE]
    assert especie.ficha_publicada is True


@pytest.mark.parametrize(
    ("cambio", "texto"),
    [
        ({"historia": "Texto con *cursiva* suelta."}, "asterisco"),
        ({"datos_curiosos": ["(1) numerado"]}, "numerac"),
        ({"fuentes": []}, "fuentes"),
        ({"confianza": "regular"}, "confianza"),
        ({"nombre_cientifico": ""}, "nombre_cientifico"),
        ({"historia": None, "datos_curiosos": []}, "historia"),
        ({"publicada": "si"}, "publicada"),
        ({"clave_extra": 1}, "clave"),
    ],
)
def test_un_archivo_con_una_ficha_mala_no_guarda_nada(db, tmp_path, cambio, texto):
    buena = ficha_de_archivo(nombre_cientifico="Especie buena", nombre_comun="Buena")
    ruta = escribir(tmp_path, buena, ficha_de_archivo(**cambio))

    with pytest.raises(CommandError, match=texto):
        cargar(ruta)
    assert Especie.objects.count() == 0


def test_un_nombre_cientifico_repetido_en_el_archivo_se_rechaza(db, tmp_path):
    ruta = escribir(tmp_path, ficha_de_archivo(), ficha_de_archivo(nombre_comun="Otra"))
    with pytest.raises(CommandError, match="repet"):
        cargar(ruta)


def test_un_archivo_inexistente_da_un_error_claro(db, tmp_path):
    with pytest.raises(CommandError, match="No se pudo leer"):
        cargar(str(tmp_path / "no_existe.json"))


# --- el comando: vincular árboles ------------------------------------------------------------


def arbol_sin_especie(codigo, cientifico, comun):
    arbol = arbol_de_prueba(codigo)
    textos = {"nombre_cientifico": cientifico, "nombre_comun": comun}
    Arbol.objects.filter(pk=arbol.pk).update(especie=None, valores_originales=textos)
    return arbol.pk


def test_el_comando_vincula_los_arboles_sin_especie_por_el_nombre_de_la_planilla(
    sectores, tmp_path
):
    pk = arbol_sin_especie("S01-A010", "Especie probatoria", "Probatoria")
    Especie.objects.filter(nombre_cientifico="Schinus molle").delete()

    salida = cargar(escribir(tmp_path, ficha_de_archivo()))

    arbol = Arbol.objects.get(pk=pk)
    assert arbol.especie.nombre_cientifico == "Especie probatoria"
    assert arbol_por_codigo("S01-A010").ficha_especie["historia"] == "Una historia de prueba."
    assert "1 árboles vinculados" in salida


def test_los_arboles_sin_especie_conocida_quedan_como_estaban(sectores, tmp_path):
    pk = arbol_sin_especie("S01-A011", "Por verificar", "No identificado")

    cargar(escribir(tmp_path, ficha_de_archivo()))

    arbol = Arbol.objects.get(pk=pk)
    assert arbol.especie is None
    assert not Especie.objects.filter(nombre_cientifico__icontains="verificar").exists()
    assert arbol_por_codigo("S01-A011").ficha_especie is None


def test_el_modo_seco_cuenta_los_vinculos_sin_guardarlos(sectores, tmp_path):
    pk = arbol_sin_especie("S01-A012", "Especie probatoria", "Probatoria")

    salida = cargar(escribir(tmp_path, ficha_de_archivo()), "--seco")

    assert Arbol.objects.get(pk=pk).especie is None
    assert "1 árboles vinculados" in salida


# --- el archivo real -------------------------------------------------------------------------


@pytest.fixture(scope="module")
def archivo_real():
    return json.loads(RUTA_HISTORIAS.read_text(encoding="utf-8"))["fichas"]


def test_el_archivo_real_trae_las_20_fichas_y_se_carga_completo(db, archivo_real):
    assert len(archivo_real) == 20

    cargar(str(RUTA_HISTORIAS))

    assert Especie.objects.filter(ficha_publicada=True).count() == 20
    assert Especie.objects.filter(confianza_ficha="baja").count() == 4


def test_las_cuatro_provisionales_son_baja_publicadas_y_marcadas(archivo_real):
    provisionales = {f["nombre_comun"] for f in archivo_real if f["provisional"]}
    assert provisionales == {"Molle chileno", "Pino", "Cupania", "Mimosa"}
    assert {f["nombre_comun"] for f in archivo_real if f["confianza"] == "baja"} == provisionales
    assert all(f["publicada"] for f in archivo_real)


def test_el_texto_publicable_no_trae_avisos_internos_ni_marcas(archivo_real):
    for ficha in archivo_real:
        textos = [ficha["historia"] or "", *ficha["datos_curiosos"]]
        for texto in textos:
            assert "*" not in texto, ficha["nombre_comun"]
            assert "no pude" not in texto.lower(), ficha["nombre_comun"]
        assert ficha["historia"] and ficha["fuentes"], ficha["nombre_comun"]
        assert ficha["notas_revision"], ficha["nombre_comun"]


def test_el_cedro_no_publica_el_dato_que_el_documento_manda_omitir(archivo_real):
    cedro = next(f for f in archivo_real if f["nombre_comun"] == "Cedro americano")
    assert not any("no es un cedro verdadero" in d.lower() for d in cedro["datos_curiosos"])
    assert any("no es un cedro verdadero" in n.lower() for n in cedro["notas_revision"])


def test_los_nombres_del_archivo_coinciden_con_los_de_la_planilla(archivo_real):
    por_comun = {f["nombre_comun"]: f["nombre_cientifico"] for f in archivo_real}
    assert por_comun["Huarango"] == "Neltuma sp. (Prosopis sp.)"
    assert por_comun["Molle"] == "Schinus molle"
    assert por_comun["Limón"] == "Citrus × limon"
    assert len(por_comun) == len(set(por_comun.values())) == 20
