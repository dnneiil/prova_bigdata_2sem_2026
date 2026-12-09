"""Estágio ``rdd``: receita por usuário com a API de RDD do Spark."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from mercadofacil.arquivos import escrever_csv
from mercadofacil.sessao_spark import criar_sessao


def receita_por_usuario(entrada: Path) -> list[tuple[int, Decimal]]:
    """Soma o ``price`` das compras de cada usuário, ordenado por ``user_id``."""
    contexto = criar_sessao("rdd").sparkContext
    eventos = (
        contexto.textFile(str(entrada))  # transformação: lê linhas
        .filter(lambda linha: linha.strip() != "")
        .map(json.loads)
    )
    receitas = (
        eventos.filter(lambda evento: evento["event_type"] == "purchase")
        # Decimal a partir do texto: soma exata dos centavos, sem erro de float.
        .map(lambda evento: (int(evento["user_id"]), Decimal(str(evento["price"]))))
        # reduceByKey soma dentro de cada partição antes do shuffle.
        .reduceByKey(lambda a, b: a + b)
        .sortByKey(ascending=True)
    )
    return receitas.collect()  # ação: dispara a execução


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``user_id,revenue`` em ``saida``."""
    linhas = [
        (usuario, f"{receita:.2f}")
        for usuario, receita in receita_por_usuario(entrada)
    ]
    escrever_csv(saida, ["user_id", "revenue"], linhas)
