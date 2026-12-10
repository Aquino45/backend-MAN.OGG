"""Comando: carga la historia y los datos curiosos de las especies desde un .json."""

from django.core.management.base import BaseCommand, CommandError

from apps.censo.servicios.historias_especies import cargar_historias


def lineas_del_reporte(reporte, seco):
    """Resumen legible en español del reporte de la carga."""
    lineas = [f"Archivo: {reporte.archivo}"]
    if seco:
        lineas.append("Ensayo (--seco): no se guardó nada.")
    lineas += [
        f"Fichas de especie: {reporte.creadas} creadas, {reporte.actualizadas} actualizadas, "
        f"{reporte.omitidas} omitidas",
        f"{reporte.alias_agregados} alias agregados",
        f"{reporte.arboles_vinculados} árboles vinculados a su especie",
    ]
    if reporte.pendientes:
        lineas.append(f"{len(reporte.pendientes)} pendientes (esperan su planilla):")
        lineas += [f"  - {pendiente}" for pendiente in reporte.pendientes]
    return lineas


class Command(BaseCommand):
    help = "Carga la historia, los datos curiosos y las fuentes de las especies desde un .json."

    def add_arguments(self, parser):
        parser.add_argument("ruta", help="Ruta del archivo .json de historias")
        parser.add_argument(
            "--actualizar",
            action="store_true",
            help="Sobrescribe los textos que ya existen (conserva lo publicado)",
        )
        parser.add_argument(
            "--seco",
            action="store_true",
            help="Ensayo: hace todo, cuenta y deshace al final",
        )

    def handle(self, *args, **opciones):
        try:
            reporte = cargar_historias(
                opciones["ruta"], actualizar=opciones["actualizar"], seco=opciones["seco"]
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
        for linea in lineas_del_reporte(reporte, opciones["seco"]):
            self.stdout.write(linea)
