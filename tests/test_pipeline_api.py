"""Testes do pipeline integrado e da API."""

import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest

from estagios_util import AMOSTRA, rodar_estagio

from mercadofacil.estagios import api

CHAVES = {
    "event_counts",
    "products_por_categoria",
    "usuarios_com_receita",
    "categorias_ranqueadas",
    "top_category",
    "ml_accuracy",
    "sentiment_counts",
}


@pytest.fixture(scope="module")
def saidas(tmp_path_factory):
    """Executa os estágios encadeados pelo run.sh, como a correção."""
    pasta = tmp_path_factory.mktemp("saidas")
    passos = [
        ("stream", AMOSTRA / "events.jsonl", "event_counts.csv"),
        ("nosql", AMOSTRA / "products.json", "catalog_query.json"),
        ("rdd", AMOSTRA / "events.jsonl", "revenue_by_user.csv"),
        ("sql", AMOSTRA, "revenue_by_category.csv"),
        ("dw", pasta / "revenue_by_category.csv", "top_categories.csv"),
        ("viz", pasta / "top_categories.csv", "dashboard_dataset.csv"),
        ("ml", AMOSTRA / "features.parquet", "ml_metrics.json"),
        ("nlp", AMOSTRA / "reviews.jsonl", "sentiment.csv"),
        ("pipeline", AMOSTRA, "pipeline_summary.json"),
    ]
    for estagio, entrada, nome in passos:
        resultado = rodar_estagio(estagio, entrada, pasta / nome)
        assert resultado.returncode == 0, resultado.stderr
    return pasta


def test_pipeline_coerente_com_os_estagios(saidas):
    resumo = json.loads((saidas / "pipeline_summary.json").read_text())
    assert set(resumo) == CHAVES
    contagens = (saidas / "event_counts.csv").read_text().splitlines()[1:]
    assert resumo["event_counts"] == {l.split(",")[0]: int(l.split(",")[1]) for l in contagens}
    assert sum(resumo["event_counts"].values()) == 60
    assert resumo["products_por_categoria"] == json.loads((saidas / "catalog_query.json").read_text())
    usuarios = (saidas / "revenue_by_user.csv").read_text().splitlines()[1:]
    assert resumo["usuarios_com_receita"] == len(usuarios)
    top = [l.split(",")[0] for l in (saidas / "top_categories.csv").read_text().splitlines()[1:]]
    assert resumo["categorias_ranqueadas"] == top
    assert resumo["top_category"] == top[0] == "livros"
    assert resumo["ml_accuracy"] == json.loads((saidas / "ml_metrics.json").read_text())["accuracy"]
    assert list(resumo["sentiment_counts"]) == ["neg", "neu", "pos"]
    assert sum(resumo["sentiment_counts"].values()) == 15


@pytest.fixture(scope="module")
def servidor(saidas):
    srv = api.criar_servidor(saidas, 0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def chamar(url, metodo="GET"):
    requisicao = urllib.request.Request(url, method=metodo)
    try:
        with urllib.request.urlopen(requisicao, timeout=5) as resposta:
            return resposta.status, resposta.read()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read()


def test_api_endpoints(servidor, saidas):
    assert chamar(servidor + "/health") == (200, b'{"status": "ok"}')
    status, corpo = chamar(servidor + "/receita-por-categoria")
    lista = json.loads(corpo)
    assert status == 200 and [i["category"] for i in lista] == sorted(i["category"] for i in lista)
    assert {"category": "livros", "revenue": "885.52"} in lista
    status, corpo = chamar(servidor + "/receita-por-categoria/livros")
    assert (status, json.loads(corpo)) == (200, {"category": "livros", "revenue": "885.52"})
    status, corpo = chamar(servidor + "/top-categorias")
    top = json.loads(corpo)
    assert [i["rank"] for i in top] == list(range(1, len(top) + 1))
    assert all(set(i) == {"category", "revenue", "rank", "pct_share"} for i in top)
    status, corpo = chamar(servidor + "/resumo")
    assert json.loads(corpo) == json.loads((saidas / "pipeline_summary.json").read_text())


@pytest.mark.parametrize(
    "caminho,metodo,status",
    [
        ("/receita-por-categoria/inexistente", "GET", 404),
        ("/nao-existe", "GET", 404),
        ("/health", "POST", 405),
        ("/resumo", "DELETE", 405),
    ],
)
def test_api_erros(servidor, caminho, metodo, status):
    codigo, corpo = chamar(servidor + caminho, metodo)
    assert codigo == status
    assert list(json.loads(corpo)) == ["erro"]


def test_api_concorrente(servidor):
    with ThreadPoolExecutor(16) as executor:
        respostas = list(executor.map(lambda _: chamar(servidor + "/top-categorias"), range(64)))
    assert {status for status, _ in respostas} == {200}
    assert len({corpo for _, corpo in respostas}) == 1


def test_api_sem_arquivos_falha(tmp_path):
    with pytest.raises(FileNotFoundError):
        api.carregar_dados(tmp_path)
