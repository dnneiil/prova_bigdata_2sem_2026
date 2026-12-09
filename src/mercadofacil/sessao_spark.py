"""Criação da sessão Spark local usada pelos estágios."""

from __future__ import annotations

import os
import sys

from pyspark.sql import SparkSession


def criar_sessao(nome: str) -> SparkSession:
    """Cria, ou reaproveita, uma sessão local que funciona sem rede."""
    # Os processos Python do Spark devem usar o mesmo interpretador do driver.
    os.environ["PYSPARK_PYTHON"] = sys.executable
    sessao = (
        SparkSession.builder.master("local[2]")
        .appName(nome)
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.ui.enabled", "false")
        # O padrão de 200 partições criaria tarefas vazias para 60 eventos.
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    sessao.sparkContext.setLogLevel("ERROR")
    return sessao
