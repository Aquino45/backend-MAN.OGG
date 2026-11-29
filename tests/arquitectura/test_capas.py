"""Las capas de docs/ARQUITECTURA.md § 4 se cumplen: los contratos de `import-linter` pasan.

Los contratos viven en `pyproject.toml` (`[tool.importlinter]`), que `lint-imports` lee desde la
raíz del repo, y son los mismos que corre el job `lint` del CI. Aquí se corren desde pytest para
que un cruce de capas se vea también en la PC, con el detalle de qué módulo importa a cuál.
Sin caché, para no escribir nada en el repo.
"""

import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
COMANDO = ("lint-imports", "--no-cache")


def test_los_contratos_de_capas_se_cumplen():
    resultado = subprocess.run(COMANDO, cwd=RAIZ, capture_output=True, text=True, check=False)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
