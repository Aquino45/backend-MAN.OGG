"""«Placas QR» como sección del panel: un proxy del árbol, sin tabla ni permisos propios."""

from apps.censo.models.arbol import Arbol


class PlacasQR(Arbol):
    """Solo existe para que el panel la liste junto a sus demás secciones (`admin/placas.py`)."""

    class Meta:
        proxy = True
        default_permissions = ()
        verbose_name = "Placas QR"
        verbose_name_plural = "Placas QR"
