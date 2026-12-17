"""Llena `hoja_origen` de los árboles ya cargados con la hoja que dice su `fuente`.

La carga escribe la fuente como «<brigada>, hoja <hoja> de <archivo>.xlsx, fila <n>». Solo se lee
ese dato; si la fuente no lo trae, la hoja queda vacía. Lo que ya tenga hoja no se toca.
"""

import re

from django.db import migrations

HOJA_EN_LA_FUENTE = re.compile(r"hoja (.+?) de [^,]*\.xlsx")


def llenar_hoja_de_origen(apps, schema_editor):
    Arbol = apps.get_model("censo", "Arbol")
    for arbol in Arbol.objects.filter(hoja_origen__isnull=True).iterator():
        coincidencia = HOJA_EN_LA_FUENTE.search(arbol.fuente or "")
        if coincidencia:
            Arbol.objects.filter(pk=arbol.pk).update(hoja_origen=coincidencia.group(1))


class Migration(migrations.Migration):
    dependencies = [("censo", "0019_arbol_muerto_y_hoja_de_origen")]

    operations = [migrations.RunPython(llenar_hoja_de_origen, migrations.RunPython.noop)]
