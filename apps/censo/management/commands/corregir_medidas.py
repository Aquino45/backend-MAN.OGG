"""Comando: corrige medidas mal cargadas (ver servicios/correccion_medidas.py)."""

from django.core.management.base import BaseCommand

from apps.censo.servicios.correccion_medidas import corregir_medidas


def _texto(valores):
    return ", ".join(
        f"{campo}={'Sin dato' if valor is None else valor}" for campo, valor in valores.items()
    )


class Command(BaseCommand):
    help = "Corrige el perímetro guardado como DAP y la captura anual en 0 (repetible)."

    def add_arguments(self, parser):
        parser.add_argument("planilla", help="xlsx con la columna de perímetro")
        parser.add_argument("--seco", action="store_true", help="informa sin escribir")
        parser.add_argument(
            "--solo-co2", action="store_true", help="oculta el CO₂ erróneo sin tocar el DAP"
        )

    def handle(self, *args, **opciones):
        reporte = corregir_medidas(
            opciones["planilla"], solo_co2=opciones["solo_co2"], escribir=not opciones["seco"]
        )
        for cambio in sorted(reporte.dap, key=lambda c: c.codigo):
            self.stdout.write(
                f"{cambio.codigo}: {_texto(cambio.antes)} -> {_texto(cambio.despues)}"
            )
        titulo = "CO₂ ocultados" if opciones["solo_co2"] else "DAP corregidos"
        self.stdout.write(f"{titulo}: {len(reporte.dap)}")
        self.stdout.write(f"Capturas en 0 a «Sin dato»: {len(reporte.captura)}")
        if opciones["seco"]:
            self.stdout.write("Modo seco: no se escribió nada.")
