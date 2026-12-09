"""Estágio ``nlp``: sentimento das avaliações por léxico."""

from __future__ import annotations

import json
from pathlib import Path

from mercadofacil.arquivos import escrever_csv

POSITIVOS = frozenset(
    "excelente adorei recomendo otima rapida satisfeito perfeito funcionou "
    "bem gostei muito bastante super qualidade".split()
)
NEGATIVOS = frozenset(
    "pessimo quebrou nao ruim defeito horrivel decepcionado fraco perda".split()
)


def classificar(texto: str) -> tuple[int, str]:
    """Devolve a quantidade de tokens e o sentimento (``pos``, ``neg`` ou ``neu``)."""
    tokens = texto.split()
    positivos = sum(token in POSITIVOS for token in tokens)
    negativos = sum(token in NEGATIVOS for token in tokens)
    if positivos > negativos:
        sentimento = "pos"
    elif negativos > positivos:
        sentimento = "neg"
    else:
        sentimento = "neu"
    return len(tokens), sentimento


def analisar(entrada: Path) -> list[tuple[str, int, str]]:
    """Classifica cada avaliação, em ordem de ``review_id``."""
    linhas = []
    with entrada.open(encoding="utf-8") as arquivo:
        for linha in arquivo:
            if not linha.strip():
                continue
            review = json.loads(linha)
            tokens, sentimento = classificar(review["text"])
            linhas.append((review["review_id"], tokens, sentimento))
    return sorted(linhas)


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``review_id,tokens,sentiment`` em ``saida``."""
    escrever_csv(saida, ["review_id", "tokens", "sentiment"], analisar(entrada))
