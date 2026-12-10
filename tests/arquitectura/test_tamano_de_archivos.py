"""Ningún archivo del producto pasa del tope de líneas de docs/ARQUITECTURA.md § 4.

Cuentan `apps/`, `config/`, `scripts/` y `manage.py`. Las migraciones no cuentan (las genera
Django) y los tests tampoco. Un archivo que pasa el tope se parte por responsabilidad; si de
verdad no se puede, entra en `EXCEPCIONES` con su razón.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
TOPE_DE_LINEAS = 300
CARPETAS_DEL_PRODUCTO = ("apps", "config", "scripts")
ARCHIVOS_SUELTOS = ("manage.py",)
EXTENSIONES = frozenset({".py", ".html", ".css", ".js", ".sh"})
CARPETAS_QUE_NO_CUENTAN = frozenset({"migrations", "__pycache__"})

EXCEPCIONES = {
    "apps/censo/static/admin/censo/componentes.css": (
        "Hoja de componentes del panel: partirla cambia qué hojas carga el panel y sus tests la "
        "leen entera. Se parte con la reorganización del panel."
    ),
}
"""Archivos que pueden pasar el tope, cada uno con su razón. Se achica, no se agranda."""


def archivos_del_producto():
    for carpeta in CARPETAS_DEL_PRODUCTO:
        for ruta in sorted((RAIZ / carpeta).rglob("*")):
            if (
                ruta.is_file()
                and ruta.suffix in EXTENSIONES
                and not CARPETAS_QUE_NO_CUENTAN.intersection(ruta.parts)
            ):
                yield ruta
    yield from (RAIZ / nombre for nombre in ARCHIVOS_SUELTOS)


def lineas_de(ruta):
    return len(ruta.read_text(encoding="utf-8").splitlines())


def relativa(ruta):
    return ruta.relative_to(RAIZ).as_posix()


def test_ningun_archivo_del_producto_pasa_el_tope():
    pasados = {
        relativa(ruta): lineas_de(ruta)
        for ruta in archivos_del_producto()
        if lineas_de(ruta) > TOPE_DE_LINEAS and relativa(ruta) not in EXCEPCIONES
    }

    assert pasados == {}, f"Pasan de {TOPE_DE_LINEAS} líneas: {pasados}"


def test_cada_excepcion_existe_tiene_razon_y_sigue_haciendo_falta():
    for nombre, razon in EXCEPCIONES.items():
        ruta = RAIZ / nombre
        assert ruta.is_file(), f"{nombre} ya no existe: quítalo de las excepciones."
        assert razon.strip(), f"{nombre} no tiene razón escrita."
        assert lineas_de(ruta) > TOPE_DE_LINEAS, f"{nombre} ya cabe en el tope: quítalo."
