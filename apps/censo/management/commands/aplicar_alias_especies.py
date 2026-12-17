"""Comando: agrega alias seguros y enlaza árboles (ver servicios/alias_especies.py)."""

from django.core.management.base import BaseCommand

from apps.censo.servicios.alias_especies import aplicar_alias


class Command(BaseCommand):
    help = "Agrega variantes como alias de especie y enlaza los árboles (repetible)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="JSON de datos/especies/")
        parser.add_argument("--seco", action="store_true", help="informa sin guardar nada")

    def handle(self, *args, **opciones):
        reporte = aplicar_alias(opciones["archivo"], escribir=not opciones["seco"])
        self.stdout.write(f"Alias nuevos: {len(reporte.alias_nuevos)}")
        for nombre in reporte.sin_especie_en_catalogo:
            self.stdout.write(f"Sin especie en el catálogo: {nombre}")
        for variante, cuantos in sorted(reporte.enlazados.items()):
            self.stdout.write(f"  {variante}: {cuantos}")
        self.stdout.write(f"Árboles enlazados: {sum(reporte.enlazados.values())}")
        if opciones["seco"]:
            self.stdout.write("Modo seco: no se guardó nada.")
