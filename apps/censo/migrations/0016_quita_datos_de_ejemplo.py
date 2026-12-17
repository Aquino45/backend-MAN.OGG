"""Quita los datos de ejemplo: el campo `demo`, su permiso, su restricción y su ayuda.

Se detiene si todavía queda un árbol con `demo = true` (también en la papelera): quitar la columna
dejaría ese ejemplo convertido en un dato real del censo. Esos árboles se borran antes, a mano.
"""

from django.db import migrations, models

PERMISO_CAMBIAR_DEMO = "cambiar_demo"
CAMPO_DE_LA_AYUDA = "demo"


def exigir_que_no_queden_ejemplos(apps, schema_editor):
    """Falla con un mensaje claro si hay árboles de ejemplo."""
    Arbol = apps.get_model("censo", "Arbol")
    quedan = Arbol._base_manager.filter(demo=True).count()
    if quedan:
        raise RuntimeError(
            f"Quedan {quedan} árboles con demo=true. Bórralos antes de migrar: de lo contrario "
            "pasarían a ser datos reales del censo."
        )


def quitar_permiso_y_ayuda(apps, schema_editor):
    """Borra el permiso `cambiar_demo` (sale de los grupos solo) y la ayuda del campo `demo`."""
    Permission = apps.get_model("auth", "Permission")
    Permission.objects.filter(
        content_type__app_label="censo", codename=PERMISO_CAMBIAR_DEMO
    ).delete()
    AyudaCampo = apps.get_model("censo", "AyudaCampo")
    AyudaCampo.objects.filter(campo=CAMPO_DE_LA_AYUDA).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('censo', '0015_textos_del_panel'),
    ]

    operations = [
        migrations.RunPython(exigir_que_no_queden_ejemplos, migrations.RunPython.noop),
        migrations.RunPython(quitar_permiso_y_ayuda, migrations.RunPython.noop),
        migrations.AlterModelOptions(
            name='arbol',
            options={'ordering': ['codigo'], 'verbose_name': 'árbol', 'verbose_name_plural': 'árboles'},
        ),
        migrations.RemoveConstraint(
            model_name='arbol',
            name='arbol_demo_con_co2_es_simulado',
        ),
        migrations.RemoveField(
            model_name='arbol',
            name='demo',
        ),
        migrations.RemoveField(
            model_name='historicalarbol',
            name='demo',
        ),
        migrations.AlterField(
            model_name='ayudacampo',
            name='campo',
            field=models.CharField(choices=[('codigo', 'Código'), ('tipo_individuo', 'Tipo de individuo'), ('identificacion', 'Identificación'), ('origen', 'Origen'), ('condicion_conservacion', 'Condición de conservación'), ('altura_total_m', 'Altura total (m)'), ('dap_cm', 'DAP (cm)'), ('copa_ns_m', 'Copa norte-sur (m)'), ('copa_eo_m', 'Copa este-oeste (m)'), ('estado_general', 'Estado general'), ('estado_copa', 'Estado de la copa'), ('tronco_danos', 'Daños del tronco'), ('raices_base', 'Raíces y base'), ('interferencia_entorno', 'Interferencia del entorno'), ('co2_almacenado_kg', 'CO₂ almacenado (kg)'), ('co2_captura_anual_kg', 'CO₂ capturado por año (kg)'), ('ubicacion', 'Ubicación')], max_length=255, unique=True, verbose_name='dato'),
        ),
        migrations.AlterField(
            model_name='historicalayudacampo',
            name='campo',
            field=models.CharField(choices=[('codigo', 'Código'), ('tipo_individuo', 'Tipo de individuo'), ('identificacion', 'Identificación'), ('origen', 'Origen'), ('condicion_conservacion', 'Condición de conservación'), ('altura_total_m', 'Altura total (m)'), ('dap_cm', 'DAP (cm)'), ('copa_ns_m', 'Copa norte-sur (m)'), ('copa_eo_m', 'Copa este-oeste (m)'), ('estado_general', 'Estado general'), ('estado_copa', 'Estado de la copa'), ('tronco_danos', 'Daños del tronco'), ('raices_base', 'Raíces y base'), ('interferencia_entorno', 'Interferencia del entorno'), ('co2_almacenado_kg', 'CO₂ almacenado (kg)'), ('co2_captura_anual_kg', 'CO₂ capturado por año (kg)'), ('ubicacion', 'Ubicación')], db_index=True, max_length=255, verbose_name='dato'),
        ),
    ]
