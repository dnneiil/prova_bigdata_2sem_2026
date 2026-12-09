"""Testes do estágio nosql, incluindo o round-trip do parser e do printer."""

import json

from hypothesis import given
from hypothesis import strategies as st

from estagios_util import AMOSTRA, rodar_estagio

from mercadofacil.estagios import nosql

produtos = st.lists(
    st.fixed_dictionaries(
        {
            "title": st.text(max_size=12),
            "price": st.one_of(
                st.floats(allow_nan=False, allow_infinity=False, width=64),
                st.integers(-10**6, 10**6),
                st.integers(0, 10**6).map(str),
            ),
            "brand": st.text(max_size=8),
            "category": st.text(max_size=8),
            "product_id": st.one_of(st.integers(0, 10**9), st.integers(0, 10**9).map(str)),
        }
    ),
    max_size=8,
)


@given(produtos)
def test_round_trip_parse_print_parse(lista):
    x = json.dumps(lista)
    analisado = nosql.parse_catalogo(x)
    assert nosql.parse_catalogo(nosql.print_catalogo(analisado)) == analisado
    for doc in analisado:
        assert list(doc) == list(nosql.CAMPOS)
        assert type(doc["product_id"]) is int and type(doc["price"]) is float


def test_amostra(tmp_path):
    saida = tmp_path / "catalog_query.json"
    resultado = rodar_estagio("nosql", AMOSTRA / "products.json", saida)
    assert resultado.returncode == 0, resultado.stderr
    produtos_amostra = json.loads((AMOSTRA / "products.json").read_text())
    esperado = {}
    for p in produtos_amostra:
        esperado[p["category"]] = esperado.get(p["category"], 0) + 1
    texto = saida.read_text()
    assert json.loads(texto) == esperado
    assert list(json.loads(texto)) == sorted(esperado)


def test_agregacao_com_match_e_sort():
    colecao = nosql.Colecao()
    colecao.inserir_varios(
        [{"category": "b", "brand": "x"}, {"category": "a", "brand": "x"}, {"category": "b", "brand": "y"}]
    )
    resultado = colecao.agregar(
        [{"$match": {"brand": "x"}}, {"$group": {"_id": "$category", "n": {"$sum": 1}}}, {"$sort": {"_id": 1}}]
    )
    assert resultado == [{"_id": "a", "n": 1}, {"_id": "b", "n": 1}]
