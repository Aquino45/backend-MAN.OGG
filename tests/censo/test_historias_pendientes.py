"""BE-048: el archivo de fichas pendientes es válido, sin usos medicinales y con sus avisos."""

import re

from django.conf import settings

from apps.censo.servicios.historias_archivo import leer_archivo

ARCHIVO = settings.BASE_DIR / "datos" / "especies" / "historias-pendientes-v1.json"
MEDICINAL = re.compile(
    r"medicin|curativ|remedio|infusi|fiebre|dolor|enferm|antioxid|antibact|c[áa]ncer|diges"
    r"|terap|cicatriz|inflam|aspirina|salicina",
    re.IGNORECASE,
)
AVISO = "Identificación por confirmar."


def _fichas():
    return leer_archivo(ARCHIVO)[0]


def test_el_archivo_es_valido():
    assert len(_fichas()) == 16


def test_ningun_texto_publicable_habla_de_usos_medicinales():
    for ficha in _fichas():
        for texto in [ficha["historia"], *ficha["datos_curiosos"]]:
            assert not MEDICINAL.search(texto), (ficha["nombre_comun"], texto)


def test_la_historia_conserva_el_aviso_por_confirmar():
    for ficha in _fichas():
        por_confirmar = any("por confirmar" in nota for nota in ficha["notas_revision"])
        assert ficha["historia"].endswith(AVISO) == por_confirmar, ficha["nombre_comun"]


def test_no_trae_las_fichas_retenidas_por_ser_de_otra_especie():
    assert not {"Sauce", "Guama", "Palo verde"} & {f["nombre_comun"] for f in _fichas()}
