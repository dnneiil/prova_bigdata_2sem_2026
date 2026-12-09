"""Testes do job de ETL (silver, quarentena e gold) com registros defeituosos."""

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from mercadofacil.sessao_spark import criar_sessao

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "etl_mercadofacil", RAIZ / "aws-lab/job/etl_mercadofacil.py"
)
etl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(etl)


@pytest.fixture(scope="module")
def lago(tmp_path_factory):
    bruto = tmp_path_factory.mktemp("raw")
    eventos = [
        '{"event_id": "e1", "user_id": 1, "product_id": 10, "event_type": "purchase", "price": 10.50, "ts": 100}',
        '{"event_id": "e2", "user_id": 2, "product_id": 11, "event_type": "view", "price": 5.00, "ts": 101}',
        '{"event_id": "e1", "user_id": 1, "product_id": 10, "event_type": "purchase", "price": 10.50, "ts": 200}',
        '{"event_id": "e3", "user_id": 3, "product_id": 10, "event_type": "refund", "price": 1.00, "ts": 102}',
        '{"event_id": "e4", "user_id": 4, "product_id": 11, "event_type": "purchase", "price": -3.00, "ts": 103}',
        '{"event_id": "e5", "user_id": "abc", "product_id": 11, "event_type": "view", "price": 1.00, "ts": 104}',
        '{"event_id": "e6", "user_id": 6, "product_id": 11, "event_type": "purchase", "price": null, "ts": 105}',
        '{"event_id": "e7", "user_id": 7, "product_id": 11, "event_type": "purchase", "price": 2.25, "ts": 106}',
        "{isto nao e json",
    ]
    (bruto / "events.jsonl").write_text("\n".join(eventos) + "\n")
    produtos = [
        {"product_id": 10, "category": "livros", "brand": "a", "price": 10.5, "title": "t"},
        {"product_id": 11, "category": "moda", "brand": "b", "price": 5.0, "title": "t"},
        {"product_id": 11, "category": "moda", "brand": "b", "price": 5.0, "title": "dup"},
        {"product_id": 12, "category": None, "brand": "c", "price": 1.0, "title": "t"},
    ]
    (bruto / "products.json").write_text(json.dumps(produtos))
    saida = tmp_path_factory.mktemp("lake")
    contagens = etl.executar(criar_sessao("etl-teste"), str(bruto), str(saida))
    return saida, contagens


def test_nenhum_registro_perdido(lago):
    _, c = lago
    assert c["eventos_lidos"] == 9 == c["eventos_silver"] + c["eventos_quarentena"]
    assert c["produtos_lidos"] == 4 == c["produtos_silver"] + c["produtos_quarentena"]
    assert c["eventos_silver"] == 3


def test_motivos_da_quarentena(lago):
    saida, _ = lago
    q = pd.read_parquet(saida / "quarentena/events")
    motivos = dict(zip(q.event_id.fillna("<corrompido>"), q.motivo))
    assert motivos == {
        "e1": "duplicata_event_id",
        "e3": "event_type_fora_do_dominio",
        "e4": "price_nao_positivo",
        "e5": "user_id_nao_inteiro",
        "e6": "price_nulo",
        "<corrompido>": "json_invalido",
    }
    # A duplicata mantida é a primeira (ts=100); a rejeitada é a de ts=200.
    assert q[q.motivo == "duplicata_event_id"].ts.tolist() == ["200"]
    qp = pd.read_parquet(saida / "quarentena/products")
    assert sorted(qp.motivo) == ["category_nulo", "duplicata_product_id"]


def test_gold(lago):
    saida, _ = lago
    receita = pd.read_parquet(saida / "gold/receita_por_categoria")
    assert {r.category: str(r.revenue) for r in receita.itertuples()} == {
        "livros": "10.50",
        "moda": "2.25",
    }
    funil = pd.read_parquet(saida / "gold/funil_por_categoria").set_index("category")
    assert funil.loc["moda", "views"] == 1 and funil.loc["moda", "purchases"] == 1
