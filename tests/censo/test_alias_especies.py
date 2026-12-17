"""BE-045: las variantes de escritura se vuelven alias y los árboles se enlazan a su especie."""

import json
from io import StringIO

import pytest
from django.conf import settings
from django.core.management import call_command

from apps.censo.models import Arbol, Especie

pytestmark = pytest.mark.django_db

ARCHIVO_REAL = settings.BASE_DIR / "datos" / "especies" / "alias-seguros-v1.json"


def _correr(*opciones):
    salida = StringIO()
    call_command("aplicar_alias_especies", str(ARCHIVO_REAL), *opciones, stdout=salida)
    return salida.getvalue()


@pytest.fixture
def molle():
    especie, _ = Especie.objects.get_or_create(
        nombre_cientifico="Schinus molle", defaults={"nombre_comun": "Molle"}
    )
    return especie


@pytest.fixture
def sin_enlazar(nuevo_arbol):
    def crear(codigo, cientifico, comun="Molle"):
        arbol = nuevo_arbol(codigo)
        arbol.especie = None
        arbol.valores_originales = {"nombre_cientifico": cientifico, "nombre_comun": comun}
        arbol.save()
        return arbol

    return crear


def test_enlaza_la_variante_y_la_deja_como_alias(molle, sin_enlazar):
    sin_enlazar("S01-A001", "Schinus molle L")

    salida = _correr()

    assert Arbol.objects.get(codigo="S01-A001").especie == molle
    assert "Schinus molle L" in Especie.objects.get(pk=molle.pk).alias
    assert "Árboles enlazados: 1" in salida


def test_seco_no_guarda_nada(molle, sin_enlazar):
    sin_enlazar("S01-A001", "Schinus molle L")
    alias_antes = molle.alias

    salida = _correr("--seco")

    assert "Árboles enlazados: 1" in salida
    assert Arbol.objects.get(codigo="S01-A001").especie is None
    assert Especie.objects.get(pk=molle.pk).alias == alias_antes


def test_repetirlo_no_cambia_nada(molle, sin_enlazar):
    sin_enlazar("S01-A001", "Schinus molle L")
    _correr()

    salida = _correr()

    assert "Alias nuevos: 0" in salida
    assert "Árboles enlazados: 0" in salida


def test_no_cambia_el_estado_ni_publica_un_duplicado(molle, sin_enlazar):
    arbol = sin_enlazar("S01-A001", "Schinus molle L")
    Arbol.objects.filter(pk=arbol.pk).update(
        estado_registro="en_revision", motivos_revision="misma ubicación y misma especie"
    )

    _correr()

    enlazado = Arbol.objects.get(pk=arbol.pk)
    assert enlazado.especie == molle
    assert enlazado.estado_registro == "en_revision"
    assert enlazado.motivos_revision == "misma ubicación y misma especie"


@pytest.mark.parametrize(
    "cientifico", ["Schinus cf. terebinthifolia", "Searsia lancea", "Acacia nilotica"]
)
def test_lo_dudoso_no_se_une(molle, sin_enlazar, cientifico):
    sin_enlazar("S01-A001", cientifico)

    _correr()

    assert Arbol.objects.get(codigo="S01-A001").especie is None


def test_la_lista_no_incluye_lo_que_decide_el_especialista():
    texto = " ".join(d["variante"] for d in json.loads(ARCHIVO_REAL.read_text("utf-8"))["alias"])

    for dudoso in ("cf.", "Searsia", "Nicotiana", "Acacia", "Neltuma"):
        assert dudoso not in texto
