"""Comando: publica las fotos de los árboles que marca un manifiesto `.csv`."""

from django.core.management.base import BaseCommand, CommandError

from apps.censo.servicios.fotos_arboles import importar_fotos


class Command(BaseCommand):
    help = "Convierte a WebP las fotos incluidas en el manifiesto y retira las demás."

    def add_arguments(self, parser):
        parser.add_argument("manifiesto", help="Ruta del .csv (codigo, archivo, incluir, …)")
        parser.add_argument("originales", help="Carpeta con las fotos originales")
        parser.add_argument("--seco", action="store_true", help="Ensayo: cuenta sin escribir")

    def handle(self, *args, **opciones):
        try:
            reporte = importar_fotos(
                opciones["manifiesto"], opciones["originales"], seco=opciones["seco"]
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
        if opciones["seco"]:
            self.stdout.write("Ensayo (--seco): no se escribió nada.")
        self.stdout.write(
            f"{reporte.publicadas} fotos publicadas, {reporte.excluidas} excluidas, "
            f"{reporte.retiradas} archivos retirados, "
            f"{reporte.peso_total_bytes / 1_000_000:.1f} MB en total"
        )
