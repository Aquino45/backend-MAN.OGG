"""BE-049: ninguna ficha publica usos medicinales, ni en los archivos ni al corregir Cissus."""

import re

import pytest
from django.conf import settings
from django.core.management import call_command

from apps.censo.models import Especie
from apps.censo.servicios.historias_archivo import leer_archivo

CARPETA = settings.BASE_DIR / "datos" / "especies"
ARCHIVOS = sorted(CARPETA.glob("historias*.json"))
CORRECCION = CARPETA / "historias-correccion-cissus-v1.json"
MEDICINAL = re.compile(
    r"medicin|curativ|remedio|infusi|fiebre|antioxid|antibact|c[áa]ncer|diges|terap|cicatriz"
    r"|inflam|aspirina|salicina",
    re.IGNORECASE,
)


@pytest.mark.parametrize("archivo", ARCHIVOS, ids=lambda ruta: ruta.name)
def test_ningun_texto_publicable_habla_de_usos_medicinales(archivo):
    for ficha in leer_archivo(archivo)[0]:
        for texto in [ficha["historia"] or "", *ficha["datos_curiosos"]]:
            assert not MEDICINAL.search(texto), (ficha["nombre_comun"], texto)


@pytest.mark.django_db
def test_la_correccion_cambia_la_historia_de_cissus_y_se_puede_repetir():
    ficha = leer_archivo(CORRECCION)[0][0]
    Especie.objects.update_or_create(
        nombre_cientifico="Cissus verticillata",
        defaults={
            "nombre_comun": "Cissus",
            "historia": f"{ficha['historia']} Se usaba como material de medicina popular.",
            "fuente_ficha": "\n".join(ficha["fuentes"]),
            "ficha_publicada": True,
        },
    )

    for _ in range(2):
        call_command("cargar_historias_especies", str(CORRECCION), actualizar=True, verbosity=0)

    especie = Especie.objects.get(nombre_cientifico="Cissus verticillata")
    assert especie.historia == ficha["historia"]
    assert especie.ficha_publicada
