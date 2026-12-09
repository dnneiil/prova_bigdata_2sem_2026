"""Estágio ``stream``: contagem de eventos por tipo com Spark Structured Streaming.

O arquivo ``events.jsonl`` é fatiado em lotes, gravados em uma pasta de chegada,
como faria um produtor. A consulta de streaming lê um arquivo por microlote e mantém
a contagem acumulada no estado do Spark. A saída é o estado após o último microlote.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from pyspark.sql import DataFrame
from pyspark.sql.types import (
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
)

from mercadofacil.arquivos import escrever_csv
from mercadofacil.sessao_spark import criar_sessao

NUM_LOTES = 4

ESQUEMA_EVENTOS = StructType(
    [
        StructField("event_id", StringType()),
        StructField("user_id", LongType()),
        StructField("product_id", LongType()),
        StructField("event_type", StringType()),
        StructField("price", DoubleType()),
        StructField("ts", LongType()),
    ]
)

logger = logging.getLogger("mercadofacil")


def produzir_lotes(entrada: Path, pasta: Path, num_lotes: int = NUM_LOTES) -> int:
    """PRODUTOR: divide o arquivo em até ``num_lotes`` arquivos, em ordem de chegada."""
    linhas = [
        linha
        for linha in entrada.read_text(encoding="utf-8").splitlines()
        if linha.strip()
    ]
    tamanho = max(1, -(-len(linhas) // num_lotes))
    lotes = [linhas[i : i + tamanho] for i in range(0, len(linhas), tamanho)]
    for numero, lote in enumerate(lotes):
        # Prefixo numérico: o Spark processa os arquivos na ordem de modificação.
        (pasta / f"lote-{numero:05d}.jsonl").write_text(
            "\n".join(lote) + "\n", encoding="utf-8"
        )
    return len(lotes)


def contar_em_fluxo(entrada: Path) -> list[tuple[str, int]]:
    """Consome os eventos como fluxo e devolve a contagem acumulada por tipo."""
    sessao = criar_sessao("stream")
    estado: dict[str, int] = {}
    microlotes: list[int] = []

    def receber(lote: DataFrame, id_lote: int) -> None:
        # Modo "complete": cada microlote traz a contagem acumulada até ali.
        estado.clear()
        estado.update({linha["event_type"]: linha["count"] for linha in lote.collect()})
        microlotes.append(id_lote)

    with tempfile.TemporaryDirectory(prefix="stream-") as pasta:
        chegada = Path(pasta) / "chegada"
        chegada.mkdir()
        num_lotes = produzir_lotes(entrada, chegada)
        if num_lotes == 0:
            return []

        fluxo = (
            sessao.readStream.schema(ESQUEMA_EVENTOS)
            .option("maxFilesPerTrigger", 1)
            .json(str(chegada))
        )
        contagem = fluxo.groupBy("event_type").count()
        consulta = (
            contagem.writeStream.outputMode("complete")
            .foreachBatch(receber)
            .option("checkpointLocation", str(Path(pasta) / "checkpoint"))
            .trigger(availableNow=True)
            .start()
        )
        consulta.awaitTermination()

    logger.info("stream: %d microlotes consumidos", len(microlotes))
    return sorted(
        (tipo, quantidade) for tipo, quantidade in estado.items() if tipo is not None
    )


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``event_type,count`` em ``saida``, ordenado por ``event_type``."""
    escrever_csv(saida, ["event_type", "count"], contar_em_fluxo(entrada))
