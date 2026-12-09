"""Testes dos estágios ml e nlp."""

import json

from estagios_util import AMOSTRA, rodar_estagio

from mercadofacil.estagios import ml, nlp


def test_ml_amostra_e_reprodutivel(tmp_path):
    saidas = [tmp_path / "a.json", tmp_path / "b.json"]
    for saida in saidas:
        resultado = rodar_estagio("ml", AMOSTRA / "features.parquet", saida)
        assert resultado.returncode == 0, resultado.stderr
    assert saidas[0].read_bytes() == saidas[1].read_bytes()
    metrica = json.loads(saidas[0].read_text())
    assert list(metrica) == ["accuracy"]
    assert 0.0 <= metrica["accuracy"] <= 1.0
    assert metrica["accuracy"] == round(metrica["accuracy"], 4)


def test_ml_nao_usa_event_type_idx():
    assert "event_type_idx" not in ml.FEATURES
    assert ml.FEATURES == ["price", "price_ratio", "user_bucket"]


def test_nlp_regras_e_empates():
    assert nlp.classificar("otima qualidade entrega rapida satisfeito") == (5, "pos")
    assert nlp.classificar("decepcionado produto fraco perda de dinheiro") == (6, "neg")
    assert nlp.classificar("razoavel cumpre o basico") == (4, "neu")
    assert nlp.classificar("bom mas quebrou e ruim excelente") == (6, "neg")
    assert nlp.classificar("excelente nao") == (2, "neu")
    assert nlp.classificar("Excelente") == (1, "neu"), "sem alterar maiúsculas"
    assert nlp.classificar("") == (0, "neu")


def test_nlp_amostra(tmp_path):
    saida = tmp_path / "sentiment.csv"
    resultado = rodar_estagio("nlp", AMOSTRA / "reviews.jsonl", saida)
    assert resultado.returncode == 0, resultado.stderr
    linhas = saida.read_text().splitlines()
    assert linhas[0] == "review_id,tokens,sentiment"
    ids = [l.split(",")[0] for l in linhas[1:]]
    assert ids == sorted(ids) and len(ids) == 15
    reviews = {
        r["review_id"]: r
        for r in map(json.loads, (AMOSTRA / "reviews.jsonl").read_text().splitlines())
    }
    for linha in linhas[1:]:
        review_id, tokens, _ = linha.split(",")
        assert int(tokens) == len(reviews[review_id]["text"].split())
