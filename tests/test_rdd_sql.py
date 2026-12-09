"""Testes dos estágios rdd e sql."""

import json
from decimal import Decimal

import pandas as pd

from estagios_util import AMOSTRA, rodar_estagio

from mercadofacil.estagios import rdd


def test_rdd_amostra(tmp_path):
    saida = tmp_path / "revenue_by_user.csv"
    resultado = rodar_estagio("rdd", AMOSTRA / "events.jsonl", saida)
    assert resultado.returncode == 0, resultado.stderr
    totais: dict[int, Decimal] = {}
    for linha in (AMOSTRA / "events.jsonl").read_text().splitlines():
        e = json.loads(linha)
        if e["event_type"] == "purchase":
            totais[e["user_id"]] = totais.get(e["user_id"], Decimal(0)) + Decimal(str(e["price"]))
    esperado = "".join(f"{u},{v:.2f}\n" for u, v in sorted(totais.items()))
    assert saida.read_text() == "user_id,revenue\n" + esperado


def test_rdd_ordem_numerica_e_soma_exata(tmp_path):
    entrada = tmp_path / "e.jsonl"
    eventos = [
        {"user_id": 10, "event_type": "purchase", "price": 0.1},
        {"user_id": 10, "event_type": "purchase", "price": 0.2},
        {"user_id": 9, "event_type": "purchase", "price": 1.005},
        {"user_id": 9, "event_type": "view", "price": 50.0},
        {"user_id": 11, "event_type": "view", "price": 3.0},
    ]
    entrada.write_text("".join(json.dumps(e) + "\n" for e in eventos))
    assert rdd.receita_por_usuario(entrada) == [(9, Decimal("1.005")), (10, Decimal("0.3"))]


def test_sql_amostra(tmp_path):
    saida = tmp_path / "revenue_by_category.csv"
    resultado = rodar_estagio("sql", AMOSTRA, saida)
    assert resultado.returncode == 0, resultado.stderr
    eventos = pd.read_parquet(AMOSTRA / "events.parquet")
    produtos = pd.read_parquet(AMOSTRA / "products.parquet")
    compras = eventos[eventos.event_type == "purchase"].merge(produtos[["product_id", "category"]], on="product_id")
    esperado = compras.groupby("category")["price"].apply(lambda s: sum(Decimal(str(v)) for v in s))
    linhas = "".join(f"{c},{v:.2f}\n" for c, v in sorted(esperado.items()))
    assert saida.read_text() == "category,revenue\n" + linhas
    # Conferido no planejamento: livros R$ 885,52 e eletrônicos R$ 679,58.
    assert "livros,885.52\n" in saida.read_text()
    assert "eletronicos,679.58\n" in saida.read_text()


def test_sql_rejeita_arquivo(tmp_path):
    resultado = rodar_estagio("sql", AMOSTRA / "events.parquet", tmp_path / "s.csv")
    assert resultado.returncode != 0
