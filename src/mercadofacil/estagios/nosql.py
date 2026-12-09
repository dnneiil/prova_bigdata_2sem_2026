"""Estágio ``nosql``: catálogo no modelo de documentos.

Cada produto é um documento autocontido em uma coleção. A contagem por categoria
é uma agregação ``$group`` sobre a coleção, no estilo do MongoDB.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from mercadofacil.arquivos import escrever_json

CAMPOS = ("product_id", "category", "brand", "price", "title")

Documento = dict[str, Any]


def parse_catalogo(texto: str) -> list[Documento]:
    """PARSER: converte o texto JSON em documentos normalizados.

    ``product_id`` vira ``int``, ``price`` vira ``float`` e os campos seguem a ordem
    ``product_id, category, brand, price, title``.
    """
    dados = json.loads(texto)
    if not isinstance(dados, list):
        raise ValueError("o catálogo deve ser um array JSON de produtos")
    documentos = []
    for item in dados:
        faltantes = [campo for campo in CAMPOS if campo not in item]
        if faltantes:
            raise ValueError(f"produto sem os campos {faltantes}: {item!r}")
        documentos.append(
            {
                "product_id": int(item["product_id"]),
                "category": item["category"],
                "brand": item["brand"],
                "price": float(item["price"]),
                "title": item["title"],
            }
        )
    return documentos


def print_catalogo(documentos: Iterable[Documento]) -> str:
    """PRINTER: serializa os documentos como array JSON, na ordem dos campos."""
    lista = [{campo: doc[campo] for campo in CAMPOS} for doc in documentos]
    return json.dumps(lista, ensure_ascii=False, indent=2) + "\n"


class Colecao:
    """Coleção de documentos em memória com uma agregação mínima."""

    def __init__(self) -> None:
        self._documentos: list[Documento] = []

    def inserir_varios(self, documentos: Iterable[Documento]) -> None:
        """Insere cópias dos documentos, como um ``insert_many``."""
        self._documentos.extend(copy.deepcopy(doc) for doc in documentos)

    def encontrar(self, filtro: Documento | None = None) -> Iterator[Documento]:
        """Devolve os documentos cujos campos são iguais aos do filtro."""
        filtro = filtro or {}
        for doc in self._documentos:
            if all(doc.get(campo) == valor for campo, valor in filtro.items()):
                yield copy.deepcopy(doc)

    def agregar(self, estagios: list[Documento]) -> list[Documento]:
        """Executa um pipeline com os estágios ``$match``, ``$group`` e ``$sort``.

        No ``$group``, aceita ``_id: "$campo"`` e acumuladores ``{"$sum": 1}``.
        """
        resultado = list(self.encontrar())
        for estagio in estagios:
            (operador, argumento), = estagio.items()
            if operador == "$match":
                resultado = [
                    doc
                    for doc in resultado
                    if all(doc.get(c) == v for c, v in argumento.items())
                ]
            elif operador == "$group":
                resultado = _agrupar(resultado, argumento)
            elif operador == "$sort":
                for campo, direcao in reversed(list(argumento.items())):
                    resultado.sort(key=lambda d: d[campo], reverse=direcao < 0)
            else:
                raise ValueError(f"estágio de agregação não suportado: {operador}")
        return resultado


def _agrupar(documentos: list[Documento], especificacao: Documento) -> list[Documento]:
    chave = especificacao["_id"]
    if not (isinstance(chave, str) and chave.startswith("$")):
        raise ValueError("o _id do $group deve ser uma referência '$campo'")
    grupos: dict[Any, Documento] = {}
    for doc in documentos:
        valor = doc.get(chave[1:])
        grupo = grupos.setdefault(valor, {"_id": valor})
        for nome, acumulador in especificacao.items():
            if nome == "_id":
                continue
            if acumulador != {"$sum": 1}:
                raise ValueError(f"acumulador não suportado: {acumulador}")
            grupo[nome] = grupo.get(nome, 0) + 1
    return list(grupos.values())


def contar_por_categoria(colecao: Colecao) -> dict[str, int]:
    """Consulta: quantidade de produtos por categoria."""
    resultado = colecao.agregar(
        [
            {"$group": {"_id": "$category", "quantidade": {"$sum": 1}}},
            {"$sort": {"_id": 1}},
        ]
    )
    return {doc["_id"]: doc["quantidade"] for doc in resultado}


def executar(entrada: Path, saida: Path) -> None:
    """Carrega o catálogo na coleção e grava ``{categoria: quantidade}``."""
    colecao = Colecao()
    colecao.inserir_varios(parse_catalogo(entrada.read_text(encoding="utf-8")))
    escrever_json(saida, contar_por_categoria(colecao))
