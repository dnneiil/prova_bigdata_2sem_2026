"""Funções auxiliares dos testes dos estágios."""

import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
AMOSTRA = RAIZ / "data/amostra"


def rodar_estagio(estagio: str, entrada: Path, saida: Path) -> subprocess.CompletedProcess:
    """Executa o estágio pelo run.sh, como a correção faz."""
    return subprocess.run(
        [str(RAIZ / "run.sh"), estagio, "--input", str(entrada), "--output", str(saida)],
        capture_output=True,
        text=True,
    )
