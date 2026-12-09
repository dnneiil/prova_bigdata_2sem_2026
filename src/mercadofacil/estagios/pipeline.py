"""Estágio ``pipeline``: executa os estágios em sequência e resume os resultados."""

from __future__ import annotations

import csv
import json
import logging
import tempfile
from pathlib import Path
from typing import Any

from mercadofacil.arquivos import escrever_json
from mercadofacil.estagios import dw, ml, nlp, nosql, rdd, sql, stream, viz

logger = logging.getLogger("mercadofacil")


def _ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def executar_estagios(bruto: Path, pasta: Path) -> dict[str, Path]:
    """Executa os estágios sobre ``bruto`` e grava as saídas em ``pasta``."""
    saidas = {
        "stream": pasta / "event_counts.csv",
        "nosql": pasta / "catalog_query.json",
        "rdd": pasta / "revenue_by_user.csv",
        "sql": pasta / "revenue_by_category.csv",
        "dw": pasta / "top_categories.csv",
        "viz": pasta / "dashboard_dataset.csv",
        "ml": pasta / "ml_metrics.json",
        "nlp": pasta / "sentiment.csv",
    }
    passos = [
        (stream, bruto / "events.jsonl", saidas["stream"]),
        (nosql, bruto / "products.json", saidas["nosql"]),
        (rdd, bruto / "events.jsonl", saidas["rdd"]),
        (sql, bruto, saidas["sql"]),
        (dw, saidas["sql"], saidas["dw"]),
        (viz, saidas["dw"], saidas["viz"]),
        (ml, bruto / "features.parquet", saidas["ml"]),
        (nlp, bruto / "reviews.jsonl", saidas["nlp"]),
    ]
    for modulo, entrada, saida in passos:
        nome = modulo.__name__.rsplit(".", 1)[-1]
        logger.info("pipeline: executando %s", nome)
        modulo.executar(entrada, saida)
    return saidas


def resumir(saidas: dict[str, Path]) -> dict[str, Any]:
    """Monta o resumo com as chaves exigidas pelo enunciado."""
    eventos = {
        linha["event_type"]: int(linha["count"]) for linha in _ler_csv(saidas["stream"])
    }
    ranking = sorted(_ler_csv(saidas["dw"]), key=lambda linha: int(linha["rank"]))
    categorias = [linha["category"] for linha in ranking]
    sentimentos = {"neg": 0, "neu": 0, "pos": 0}
    for linha in _ler_csv(saidas["nlp"]):
        sentimentos[linha["sentiment"]] += 1
    return {
        "event_counts": eventos,
        "products_por_categoria": json.loads(saidas["nosql"].read_text(encoding="utf-8")),
        "usuarios_com_receita": len(_ler_csv(saidas["rdd"])),
        "categorias_ranqueadas": categorias,
        "top_category": categorias[0] if categorias else None,
        "ml_accuracy": float(
            json.loads(saidas["ml"].read_text(encoding="utf-8"))["accuracy"]
        ),
        "sentiment_counts": sentimentos,
    }


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``pipeline_summary.json`` em ``saida``."""
    if not entrada.is_dir():
        raise NotADirectoryError(f"a entrada do pipeline deve ser um diretório: {entrada}")
    with tempfile.TemporaryDirectory(prefix="pipeline-") as pasta:
        resumo = resumir(executar_estagios(entrada, Path(pasta)))
    escrever_json(saida, resumo)
