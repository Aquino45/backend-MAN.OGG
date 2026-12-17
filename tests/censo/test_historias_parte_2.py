"""BE-037: alias, fichas que esperan su planilla y sinónimos en la carga de historias."""

import json
from pathlib import Path

import pytest
from django.core.management.base import CommandError

from apps.censo.models import Arbol, Especie
from apps.censo.selectores import arbol_por_codigo
from tests.censo.test_historias_especies import (
    arbol_sin_especie,
    cargar,
    escribir,
    ficha_de_archivo,
)

RAIZ = Path(__file__).resolve().parents[2] / "datos" / "especies"
PARTE_1 = RAIZ / "historias-v0.json"
PARTE_2 = RAIZ / "historias-parte-2-v0.json"


def archivo(tmp_path, fichas, sinonimos=()):
    ruta = tmp_path / "historias.json"
    contenido = {"version": "0", "estado": "p", "fuente": "p", "fichas": fichas}
    contenido["sinonimos"] = list(sinonimos)
    ruta.write_text(json.dumps(contenido), encoding="utf-8")
    return str(ruta)


def sinonimo(de="Especie probatoria", alias=("Otro nombre",), nota="Nota de prueba."):
    return {"de": de, "alias": list(alias), "nota": nota}


# --- alias -----------------------------------------------------------------------------------


def test_los_alias_de_una_ficha_nueva_se_guardan(db, tmp_path):
    cargar(archivo(tmp_path, [ficha_de_archivo(alias=["Nombre viejo", "Otro"])]))

    assert Especie.objects.get().alias.splitlines() == ["Nombre viejo", "Otro"]


def test_a_una_especie_existente_se_le_suman_los_alias_sin_quitar_ninguno(db, tmp_path):
    Especie.objects.create(nombre_cientifico="Especie probatoria", alias="Propio\nOtro")

    cargar(archivo(tmp_path, [ficha_de_archivo(alias=["otro", "Nuevo"])]))

    assert Especie.objects.get().alias.splitlines() == ["Propio", "Otro", "Nuevo"]


def test_un_alias_que_choca_con_otra_especie_rechaza_todo_el_archivo(db, tmp_path):
    Especie.objects.create(nombre_cientifico="Otra especie", nombre_comun="Molle")
    ruta = archivo(tmp_path, [ficha_de_archivo(alias=["Molle"])])

    with pytest.raises(CommandError, match="Molle"):
        cargar(ruta)
    assert Especie.objects.count() == 1


# --- fichas que esperan su planilla ----------------------------------------------------------


def en_espera(**extra):
    return ficha_de_archivo(
        nombre_cientifico="Fraxinus sp.",
        nombre_comun="Fresno",
        esperar_planilla=True,
        confianza="baja",
        provisional=True,
        **extra,
    )


def test_una_ficha_en_espera_sin_arboles_no_crea_nada_y_queda_pendiente(db, tmp_path):
    salida = cargar(archivo(tmp_path, [en_espera()]))

    assert Especie.objects.count() == 0
    assert "1 pendientes" in salida
    assert "Fresno" in salida


def test_una_ficha_en_espera_se_crea_con_el_cientifico_exacto_de_la_planilla(sectores, tmp_path):
    pk = arbol_sin_especie("S02-A010", "Fraxinus  excelsior", "Fresno")
    arbol_sin_especie("S02-A011", "fraxinus excelsior", "FRESNO")

    salida = cargar(archivo(tmp_path, [en_espera()]))

    especie = Especie.objects.get(nombre_comun="Fresno")
    assert especie.nombre_cientifico == "Fraxinus  excelsior"
    assert (especie.ficha_publicada, especie.publicacion_provisional) == (True, True)
    assert Arbol.objects.get(pk=pk).especie == especie
    assert arbol_por_codigo("S02-A010").ficha_especie["historia"] == "Una historia de prueba."
    assert "2 árboles vinculados" in salida
    assert "pendientes" not in salida


def test_una_ficha_en_espera_con_varios_cientificos_queda_pendiente_sin_adivinar(
    sectores, tmp_path
):
    arbol_sin_especie("S02-A010", "Fraxinus excelsior", "Fresno")
    arbol_sin_especie("S02-A011", "Fraxinus uhdei", "Fresno")

    salida = cargar(archivo(tmp_path, [en_espera()]))

    assert Especie.objects.filter(nombre_comun="Fresno").count() == 0
    assert "Fraxinus excelsior" in salida and "Fraxinus uhdei" in salida


def test_una_ficha_en_espera_ignora_los_arboles_por_verificar(sectores, tmp_path):
    arbol_sin_especie("S02-A010", "Por verificar", "Fresno")

    cargar(archivo(tmp_path, [en_espera()]))

    assert Especie.objects.filter(nombre_comun="Fresno").count() == 0


def test_una_ficha_en_espera_usa_los_alias_para_encontrar_los_arboles(sectores, tmp_path):
    arbol_sin_especie("S02-A010", "Fraxinus excelsior", "Fresno europeo")

    cargar(archivo(tmp_path, [en_espera(alias=["Fresno europeo"])]))

    assert Especie.objects.get(nombre_comun="Fresno").nombre_cientifico == "Fraxinus excelsior"


def test_volver_a_cargar_crea_la_ficha_en_espera_cuando_llegan_los_arboles(sectores, tmp_path):
    ruta = archivo(tmp_path, [en_espera()])
    arbol_sin_especie("S02-A010", "Por verificar", "Otro")
    cargar(ruta)
    assert not Especie.objects.filter(nombre_comun="Fresno").exists()

    arbol_sin_especie("S02-A011", "Fraxinus excelsior", "Fresno")
    cargar(ruta)
    segunda = cargar(ruta)

    assert Especie.objects.filter(nombre_comun="Fresno").count() == 1
    assert "0 creadas, 0 actualizadas" in segunda


def test_el_modo_seco_no_crea_las_fichas_en_espera(sectores, tmp_path):
    pk = arbol_sin_especie("S02-A010", "Fraxinus excelsior", "Fresno")

    salida = cargar(archivo(tmp_path, [en_espera()]), "--seco")

    assert not Especie.objects.filter(nombre_comun="Fresno").exists()
    assert Arbol.objects.get(pk=pk).especie is None
    assert "1 creadas" in salida


# --- sinónimos -------------------------------------------------------------------------------


def test_un_sinonimo_suma_su_alias_a_la_especie_y_deja_una_nota_interna(db, tmp_path):
    cargar(archivo(tmp_path, [ficha_de_archivo()], [sinonimo()]))

    especie = Especie.objects.get()
    assert especie.alias.splitlines() == ["Otro nombre"]
    assert "Otro nombre" in especie.notas_revision
    assert "Nota de prueba." in especie.notas_revision


def test_un_sinonimo_vincula_los_arboles_que_llegan_con_ese_nombre(sectores, tmp_path):
    pk = arbol_sin_especie("S02-A010", "Otro nombre", "Otro nombre")

    cargar(archivo(tmp_path, [ficha_de_archivo()], [sinonimo()]))

    assert Arbol.objects.get(pk=pk).especie.nombre_cientifico == "Especie probatoria"


def test_un_sinonimo_no_duplica_el_alias_ni_la_nota_al_repetir(db, tmp_path):
    ruta = archivo(tmp_path, [ficha_de_archivo()], [sinonimo()])
    cargar(ruta)
    antes = Especie.objects.values_list("alias", "notas_revision").get()

    salida = cargar(ruta)

    assert Especie.objects.values_list("alias", "notas_revision").get() == antes
    assert "0 alias agregados" in salida


def test_un_sinonimo_de_una_especie_que_no_existe_rechaza_todo(db, tmp_path):
    ruta = archivo(tmp_path, [ficha_de_archivo()], [sinonimo(de="No existe")])

    with pytest.raises(CommandError, match="No existe"):
        cargar(ruta)
    assert Especie.objects.count() == 0


def test_un_sinonimo_que_choca_con_otra_especie_rechaza_todo(db, tmp_path):
    Especie.objects.create(nombre_cientifico="Otra", nombre_comun="Otro nombre")
    ruta = archivo(tmp_path, [ficha_de_archivo()], [sinonimo()])

    with pytest.raises(CommandError, match="Otro nombre"):
        cargar(ruta)
    assert Especie.objects.count() == 1


@pytest.mark.parametrize(
    "malo",
    [
        {"de": "X", "alias": [], "nota": "n"},
        {"de": "X", "alias": ["a"]},
        {"de": "", "alias": ["a"], "nota": "n"},
        {"de": "X", "alias": "a", "nota": "n"},
        {"de": "X", "alias": ["a"], "nota": "n", "extra": 1},
    ],
)
def test_un_sinonimo_mal_formado_se_rechaza(db, tmp_path, malo):
    with pytest.raises(CommandError, match="sinonimos"):
        cargar(archivo(tmp_path, [ficha_de_archivo()], [malo]))


def test_los_campos_nuevos_de_la_ficha_se_validan(db, tmp_path):
    for cambio in ({"alias": "no es lista"}, {"esperar_planilla": "si"}, {"alias": [""]}):
        with pytest.raises(CommandError):
            cargar(archivo(tmp_path, [ficha_de_archivo(**cambio)]))


def test_el_archivo_sin_sinonimos_ni_alias_sigue_valiendo(db, tmp_path):
    cargar(escribir(tmp_path, ficha_de_archivo()))

    assert Especie.objects.count() == 1


# --- el archivo real de la parte 2 -----------------------------------------------------------


@pytest.fixture(scope="module")
def parte_2():
    return json.loads(PARTE_2.read_text(encoding="utf-8"))


def test_la_parte_2_trae_39_fichas_9_sinonimos_y_ninguna_sin_identificar(parte_2):
    fichas = parte_2["fichas"]
    comunes = {f["nombre_comun"] for f in fichas}

    assert len(fichas) == 39 and len(parte_2["sinonimos"]) == 9
    assert sum(not f["esperar_planilla"] for f in fichas) == 21
    assert not comunes & {"Meijo", "Yeli", "Mango botón", "Ficus", "Ficus benjamina", "Palma real"}


def test_las_14_baja_entran_publicadas_con_la_marca_y_las_demas_sin_ella(parte_2):
    for ficha in parte_2["fichas"]:
        assert ficha["publicada"] is True
        assert ficha["provisional"] is (ficha["confianza"] == "baja")
    assert sum(f["confianza"] == "baja" for f in parte_2["fichas"]) == 14


def test_las_fuentes_llevan_solo_el_sitio_y_el_enlace(parte_2):
    for ficha in parte_2["fichas"]:
        for fuente in ficha["fuentes"]:
            sitio, enlace = fuente.split(" — ")
            assert ":" not in sitio and "*" not in sitio, fuente
            assert enlace.startswith("https://"), fuente


def test_el_texto_publicable_de_la_parte_2_no_trae_avisos_ni_referencias(parte_2):
    for ficha in parte_2["fichas"]:
        for texto in [ficha["historia"] or "", *ficha["datos_curiosos"]]:
            minuscula = texto.lower()
            assert "*" not in texto and "ver ficha" not in minuscula, ficha["nombre_comun"]
            assert "por confirmar" not in minuscula, ficha["nombre_comun"]
        assert ficha["notas_revision"], ficha["nombre_comun"]


def test_cargar_la_parte_2_despues_de_la_1_crea_21_especies_y_deja_18_pendientes(sectores):
    cargar(str(PARTE_1))
    Especie.objects.create(
        nombre_cientifico="Prosopis pallida", nombre_comun="Huarango", alias="Algarrobo"
    )
    antes = Especie.objects.count()

    salida = cargar(str(PARTE_2))

    assert Especie.objects.count() - antes == 21
    assert "18 pendientes" in salida
    assert Especie.objects.get(nombre_cientifico="Melia azedarach").alias == "Paraíso"
    assert "Ponciana" in Especie.objects.get(nombre_cientifico="Delonix regia").alias
    assert "Neltuma pallida" in Especie.objects.get(nombre_cientifico="Prosopis pallida").alias
    assert not Especie.objects.filter(nombre_comun__in=["Meijo", "Yeli", "Mango botón"]).exists()
    assert Especie.objects.filter(confianza_ficha="baja", ficha_publicada=False).count() == 0


# --- Palo verde: texto de género, cargado bajo el científico de la planilla -----------------------

HISTORIA_PALO_VERDE = (
    "Es un árbol espinoso de América, de zonas secas, cuyo nombre viene del color verde de su "
    "corteza, que hace fotosíntesis. El género honra al botánico inglés John Parkinson. Se planta "
    "como ornamental en zonas áridas."
)
DATO_PALO_VERDE = "Pierde sus hojas pequeñas en sequía, pero el tronco verde sigue trabajando."


def _ficha_palo_verde(parte_2):
    return next(f for f in parte_2["fichas"] if f["nombre_comun"] == "Palo verde")


def test_la_ficha_del_palo_verde_no_trae_el_dato_de_otra_especie(parte_2):
    ficha = _ficha_palo_verde(parte_2)

    assert ficha["historia"] == HISTORIA_PALO_VERDE
    assert ficha["datos_curiosos"] == [DATO_PALO_VERDE]
    assert "Arizona" not in " ".join([ficha["historia"], *ficha["datos_curiosos"]])
    notas = " ".join(ficha["notas_revision"])
    assert "Parkinsonia florida" in notas and "texto es de género" in notas
    assert ficha["confianza"] == "baja" and ficha["provisional"] is True


def test_el_palo_verde_se_carga_bajo_el_cientifico_de_la_planilla(sectores):
    cargar(str(PARTE_1))
    Especie.objects.create(nombre_cientifico="Prosopis pallida", nombre_comun="Huarango")
    pk = arbol_sin_especie("S02-A010", "Parkinsonia praecox", "Palo verde")

    cargar(str(PARTE_2))

    especie = Especie.objects.get(nombre_comun="Palo verde")
    assert especie.nombre_cientifico == "Parkinsonia praecox"
    assert especie.historia == HISTORIA_PALO_VERDE
    assert especie.datos_curiosos == DATO_PALO_VERDE
    assert (especie.ficha_publicada, especie.publicacion_provisional) == (True, True)
    assert especie.confianza_ficha == "baja"
    assert "Parkinsonia florida" in especie.notas_revision
    assert Arbol.objects.get(pk=pk).especie == especie
    assert not Especie.objects.filter(nombre_cientifico="Parkinsonia aculeata").exists()


def test_cargar_el_palo_verde_no_pisa_otras_fichas(sectores):
    cargar(str(PARTE_1))
    Especie.objects.create(nombre_cientifico="Prosopis pallida", nombre_comun="Huarango")
    arbol_sin_especie("S02-A010", "Parkinsonia praecox", "Palo verde")
    propia = Especie.objects.create(
        nombre_cientifico="Parkinsonia aculeata",
        nombre_comun="Palo verde",
        historia="Texto escrito en el panel.",
    )
    antes = {e.pk: _instantanea(e) for e in Especie.objects.all()}

    cargar(str(PARTE_2))

    propia.refresh_from_db()
    assert propia.historia == "Texto escrito en el panel."
    assert Especie.objects.filter(nombre_cientifico="Parkinsonia praecox").count() == 1
    for pk, (textos, alias_antes) in antes.items():
        despues = Especie.objects.get(pk=pk)
        assert _instantanea(despues)[0] == textos
        assert set(alias_antes.splitlines()) <= set(despues.alias.splitlines())


def _instantanea(especie):
    campos = ("nombre_cientifico", "nombre_comun", "historia", "datos_curiosos", "fuente_ficha")
    return tuple(getattr(especie, campo) for campo in campos), especie.alias
