"""Panel de administración (el admin de Django con Unfold), un módulo por tema.

Django lo descubre al importar `apps.censo.admin`: aquí se fijan los títulos del sitio y se importa
cada módulo, en este orden, para que sus `@admin.register` se ejecuten. `calidad` también engancha
el aviso del índice del panel al importarse.
"""

from django.contrib import admin

from config.constantes.panel import TITULO_ADMIN

# isort: off
from apps.censo.admin import capsulas  # noqa: F401  (registra las cápsulas en el panel)
from apps.censo.admin import carga  # noqa: F401  (registra «Cargar planilla» en el panel)
from apps.censo.admin import calidad  # noqa: F401  (aviso del índice y filtro de calidad)
from apps.censo.admin import catalogos  # noqa: F401  (especies, brigadas y sectores)
from apps.censo.admin import arboles  # noqa: F401  (árboles)
from apps.censo.admin import placas  # noqa: F401  (entrada «Placas QR»)
from apps.censo.admin import papelera  # noqa: F401  (papelera)

# isort: on

admin.site.site_header = TITULO_ADMIN
admin.site.site_title = TITULO_ADMIN
admin.site.index_title = TITULO_ADMIN
