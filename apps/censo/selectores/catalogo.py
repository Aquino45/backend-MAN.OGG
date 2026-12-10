"""Lecturas del catálogo: cuántos árboles tiene cada valor y cuáles quedaron fuera del catálogo.

Son del panel: ven todos los árboles vigentes, no solo los publicados.
"""

from django.db.models import Count

from apps.censo.models import Arbol, ValorCatalogo
from config.constantes.catalogos import CAMPO_ORIGEN, CAMPOS_CATALOGADOS, CAMPOS_ESTADO_ARBOL


def conteo_de_valores_de_arboles():
    """Cuántos árboles vigentes tienen cada valor, como `{(campo, valor): total}`.

    Mira los campos catalogados. Un valor del catálogo se cuenta por su texto; lo que la planilla
    trajo y no se pudo resolver se cuenta tal cual (`valores_originales`: «bueno» y «Bueno» van
    aparte). Se omiten los vacíos.
    """
    conteo = {}
    for campo in CAMPOS_ESTADO_ARBOL:
        filas = Arbol.objects.filter(**{f"{campo}__isnull": False}).values(f"{campo}__valor")
        for fila in filas.annotate(total=Count("pk")):
            conteo[(campo, fila[f"{campo}__valor"])] = fila["total"]
    filas = Arbol.objects.filter(especie__origen__isnull=False).values("especie__origen__valor")
    for fila in filas.annotate(total=Count("pk")):
        conteo[(CAMPO_ORIGEN, fila["especie__origen__valor"])] = fila["total"]
    for campo, texto in _textos_sin_resolver():
        conteo[(campo, texto)] = conteo.get((campo, texto), 0) + 1
    return conteo


def _textos_sin_resolver():
    """`(campo, texto)` de cada texto catalogado que un árbol vigente trae y no tiene resuelto."""
    resueltos = {campo: f"{campo}_id" for campo in CAMPOS_ESTADO_ARBOL}
    resueltos[CAMPO_ORIGEN] = "especie__origen_id"
    arboles = Arbol.objects.exclude(valores_originales={}).values(
        "valores_originales", *resueltos.values()
    )
    for arbol in arboles:
        for campo in CAMPOS_CATALOGADOS:
            texto = arbol["valores_originales"].get(campo)
            if isinstance(texto, str) and texto.strip() and arbol[resueltos[campo]] is None:
                yield campo, texto


def valores_fuera_del_catalogo():
    """Los valores de los árboles vigentes que no están en el catálogo, por campo y valor.

    La comparación es exacta, para que se vean las variantes de escritura. Un valor inactivo
    del catálogo cuenta como parte del catálogo. Cada elemento: `campo`, `valor`, `total_arboles`.
    """
    catalogados = set(ValorCatalogo.objects.values_list("campo", "valor"))
    return [
        {"campo": campo, "valor": valor, "total_arboles": total}
        for (campo, valor), total in sorted(conteo_de_valores_de_arboles().items())
        if (campo, valor) not in catalogados
    ]
