"""Estágio ``wordcount``: contagem de palavras no paradigma MapReduce.

Etapas: split -> map -> combine -> partição -> shuffle -> reduce -> ordenação.
Mappers e reducers rodam em processos separados e não compartilham memória, como
as tarefas de um cluster Hadoop.
"""

from __future__ import annotations

import multiprocessing
import zlib
from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path

from mercadofacil.arquivos import escrever_csv

NUM_MAPPERS = 2
NUM_REDUCERS = 2

Split = tuple[Path, int, int]
Par = tuple[str, int]


def dividir(entrada: Path, num_splits: int) -> list[Split]:
    """SPLIT: divide o arquivo em faixas de bytes ``[inicio, fim)``."""
    tamanho = entrada.stat().st_size
    limites = [tamanho * i // num_splits for i in range(num_splits + 1)]
    return [
        (entrada, inicio, fim)
        for inicio, fim in zip(limites, limites[1:])
        if inicio < fim
    ]


def ler_split(split: Split) -> Iterator[str]:
    """Lê as linhas que começam dentro do split.

    A linha que cruza o limite pertence ao split em que começou, a mesma regra do
    Hadoop. Assim, nenhuma linha é perdida ou lida duas vezes.
    """
    caminho, inicio, fim = split
    with caminho.open("rb") as arquivo:
        if inicio > 0:
            # Recua um byte e descarta até a quebra de linha: se o split começa
            # exatamente no início de uma linha, só a quebra anterior é descartada.
            arquivo.seek(inicio - 1)
            arquivo.readline()
        while arquivo.tell() < fim:
            yield arquivo.readline().decode("utf-8")


def mapear(linha: str) -> Iterator[Par]:
    """MAP: emite ``(palavra, 1)`` para cada palavra da linha."""
    for palavra in linha.split():
        yield palavra, 1


def combinar(pares: Iterable[Par]) -> dict[str, int]:
    """COMBINE: soma localmente, para enviar menos pares ao shuffle."""
    parciais: dict[str, int] = defaultdict(int)
    for palavra, quantidade in pares:
        parciais[palavra] += quantidade
    return dict(parciais)


def escolher_reducer(palavra: str, num_reducers: int) -> int:
    """PARTIÇÃO: a mesma palavra vai sempre para o mesmo reducer.

    Usa CRC32 porque o ``hash()`` de textos do Python muda a cada processo.
    """
    return zlib.crc32(palavra.encode("utf-8")) % num_reducers


def tarefa_map(split: Split) -> list[list[Par]]:
    """Executa map, combine e partição de um split, em um processo próprio."""
    pares = (par for linha in ler_split(split) for par in mapear(linha))
    particoes: list[list[Par]] = [[] for _ in range(NUM_REDUCERS)]
    for palavra, parcial in combinar(pares).items():
        particoes[escolher_reducer(palavra, NUM_REDUCERS)].append((palavra, parcial))
    return particoes


def embaralhar(saidas_map: list[list[list[Par]]]) -> list[dict[str, list[int]]]:
    """SHUFFLE: reúne, para cada reducer, os parciais agrupados por palavra."""
    grupos: list[dict[str, list[int]]] = [
        defaultdict(list) for _ in range(NUM_REDUCERS)
    ]
    for particoes in saidas_map:
        for reducer, pares in enumerate(particoes):
            for palavra, parcial in pares:
                grupos[reducer][palavra].append(parcial)
    return grupos


def reduzir(palavra: str, parciais: list[int]) -> Par:
    """REDUCE: soma todos os parciais de uma palavra."""
    return palavra, sum(parciais)


def tarefa_reduce(grupo: dict[str, list[int]]) -> list[Par]:
    """Executa o reduce das palavras de uma partição, em um processo próprio."""
    return [reduzir(palavra, parciais) for palavra, parciais in grupo.items()]


def contar_palavras(entrada: Path) -> list[Par]:
    """Coordena o job e ordena por contagem decrescente e palavra crescente."""
    splits = dividir(entrada, NUM_MAPPERS)
    # "spawn" inicia processos limpos, sem herdar as threads do Spark no pipeline.
    contexto = multiprocessing.get_context("spawn")
    with contexto.Pool(max(NUM_MAPPERS, NUM_REDUCERS)) as processos:
        saidas_map = processos.map(tarefa_map, splits, chunksize=1)
        grupos = embaralhar(saidas_map)
        saidas_reduce = processos.map(tarefa_reduce, grupos, chunksize=1)
    totais = [par for saida in saidas_reduce for par in saida]
    return sorted(totais, key=lambda par: (-par[1], par[0]))


def executar(entrada: Path, saida: Path) -> None:
    """Lê os títulos em ``entrada`` e grava ``word,count`` em ``saida``."""
    escrever_csv(saida, ["word", "count"], contar_palavras(entrada))
