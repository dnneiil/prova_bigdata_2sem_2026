"""Estágio ``viz``: base do painel com a participação de cada categoria."""

from __future__ import annotations

import csv
from pathlib import Path

from mercadofacil.arquivos import escrever_csv


def montar_dataset(entrada: Path) -> list[tuple[str, str, int, str]]:
    """Calcula ``pct_share = revenue / soma das revenue × 100``, por ``rank``."""
    with entrada.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    total = sum(float(linha["revenue"]) for linha in linhas)
    resultado = []
    for linha in sorted(linhas, key=lambda item: int(item["rank"])):
        receita = float(linha["revenue"])
        participacao = receita / total * 100 if total else 0.0
        resultado.append(
            (linha["category"], f"{receita:.2f}", int(linha["rank"]), f"{participacao:.2f}")
        )
    return resultado


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``category,revenue,rank,pct_share`` em ``saida``."""
    escrever_csv(
        saida, ["category", "revenue", "rank", "pct_share"], montar_dataset(entrada)
    )
