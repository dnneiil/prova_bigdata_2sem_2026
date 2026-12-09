"""Estágio ``dw``: ranking das categorias de maior receita."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from mercadofacil.arquivos import escrever_csv

TOP_N = 5


def ler_receitas(entrada: Path) -> list[tuple[str, Decimal]]:
    """Lê ``category,revenue`` com a receita em ``Decimal``."""
    with entrada.open(encoding="utf-8", newline="") as arquivo:
        return [
            (linha["category"], Decimal(linha["revenue"]))
            for linha in csv.DictReader(arquivo)
        ]


def ranquear(receitas: list[tuple[str, Decimal]]) -> list[tuple[str, str, int]]:
    """Ordena por receita decrescente e categoria crescente e numera do 1 ao 5."""
    ordenadas = sorted(receitas, key=lambda par: (-par[1], par[0]))[:TOP_N]
    return [
        (categoria, f"{receita:.2f}", posicao)
        for posicao, (categoria, receita) in enumerate(ordenadas, start=1)
    ]


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``category,revenue,rank`` em ``saida``."""
    escrever_csv(saida, ["category", "revenue", "rank"], ranquear(ler_receitas(entrada)))
