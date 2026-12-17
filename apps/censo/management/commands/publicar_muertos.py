"""Comando: publica los árboles muertos que solo estaban en revisión por estar muertos."""

from django.core.management.base import BaseCommand

from apps.censo.servicios.publicar_muertos import publicar_muertos


class Command(BaseCommand):
    help = (
        "Publica los muertos cuyo único motivo era «Árbol muerto» y quita esa línea a los que "
        "tienen otros motivos. Se puede repetir; no toca a los vivos."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--seco",
            action="store_true",
            help="Ensayo: hace todo, cuenta y deshace al final",
        )

    def handle(self, *args, **opciones):
        seco = opciones["seco"]
        reporte = publicar_muertos(escribir=not seco)
        if seco:
            self.stdout.write("Ensayo (--seco): no se guardó nada.")
        self.stdout.write(f"Muertos con el motivo «Árbol muerto»: {reporte.revisados}")
        self.stdout.write(f"Publicados: {reporte.publicados}")
        self.stdout.write(f"Siguen en revisión por otro problema: {reporte.siguen_en_revision}")
        self.stdout.write(f"Línea quitada (siguen en revisión): {reporte.linea_quitada}")
