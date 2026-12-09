"""Escrita dos arquivos de saída no formato exigido pelo enunciado."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any


def escrever_csv(
    caminho: Path, cabecalho: Sequence[str], linhas: Iterable[Sequence[Any]]
) -> None:
    """Grava um CSV em UTF-8, com cabeçalho, separador ``,`` e quebra ``\\n``."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(cabecalho)
        escritor.writerows(linhas)


def escrever_json(caminho: Path, conteudo: Any) -> None:
    """Grava um JSON em UTF-8 com chaves ordenadas."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(conteudo, ensure_ascii=False, indent=2, sort_keys=True)
    caminho.write_text(texto + "\n", encoding="utf-8", newline="\n")
