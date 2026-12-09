"""Job de ETL da MercadoFacil: raw -> silver (+ quarentena) -> gold.

Roda no AWS Glue 4.0 (Spark 3.3) e localmente (Spark 3.5), com o mesmo código:

    # local
    python aws-lab/job/etl_mercadofacil.py --entrada data/amostra --saida /tmp/lake
    # Glue: --entrada s3://<bucket>/raw --saida s3://<bucket>
    #       --eventos s3://<bucket>/raw/events/ --produtos s3://<bucket>/raw/products/

Saídas em ``<saida>/silver``, ``<saida>/quarentena`` e ``<saida>/gold``.
Usa apenas recursos disponíveis no Spark 3.3.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

DOMINIO_EVENTOS = ("view", "add_to_cart", "purchase")
CAMPOS_EVENTOS = ("event_id", "user_id", "product_id", "event_type", "price", "ts")
CAMPOS_PRODUTOS = ("product_id", "category", "brand", "price", "title")

logger = logging.getLogger("etl_mercadofacil")


def esquema_texto(campos: Sequence[str]) -> StructType:
    """Lê tudo como texto: um valor de tipo errado vira motivo de rejeição, não nulo."""
    return StructType(
        [StructField(c, StringType()) for c in campos]
        + [StructField("_corrompido", StringType())]
    )


def _decimal_valido(coluna: str) -> F.Column:
    return F.col(coluna).rlike(r"^-?[0-9]+(\.[0-9]+)?$")


def _inteiro_valido(coluna: str) -> F.Column:
    return F.col(coluna).rlike(r"^-?[0-9]+$")


def aplicar_regras(df: DataFrame, regras: list[tuple[str, F.Column]]) -> DataFrame:
    """Adiciona ``motivo``: a primeira regra violada, ou nulo se o registro é válido."""
    motivo = F.lit(None).cast("string")
    for nome, violada in reversed(regras):
        motivo = F.when(violada, F.lit(nome)).otherwise(motivo)
    return df.withColumn("motivo", motivo)


def separar(df: DataFrame) -> tuple[DataFrame, DataFrame]:
    """Devolve (válidos, rejeitados)."""
    return df.filter(F.col("motivo").isNull()).drop("motivo"), df.filter(
        F.col("motivo").isNotNull()
    )


def marcar_duplicatas(df: DataFrame, chave: str, ordem: str) -> DataFrame:
    """Mantém a primeira ocorrência da chave; as demais recebem o motivo ``duplicata``."""
    janela = Window.partitionBy(chave).orderBy(F.col(ordem).asc(), F.col("_linha").asc())
    return df.withColumn(
        "motivo",
        F.when(F.row_number().over(janela) > 1, F.lit(f"duplicata_{chave}")),
    )


def silver_eventos(bruto: DataFrame) -> tuple[DataFrame, DataFrame]:
    """Valida e tipa os eventos."""
    regras = [
        ("json_invalido", F.col("_corrompido").isNotNull()),
        *[(f"{c}_nulo", F.col(c).isNull() | (F.trim(F.col(c)) == "")) for c in CAMPOS_EVENTOS],
        ("user_id_nao_inteiro", ~_inteiro_valido("user_id")),
        ("product_id_nao_inteiro", ~_inteiro_valido("product_id")),
        ("ts_nao_inteiro", ~_inteiro_valido("ts")),
        ("event_type_fora_do_dominio", ~F.col("event_type").isin(*DOMINIO_EVENTOS)),
        ("price_nao_numerico", ~_decimal_valido("price")),
        ("price_nao_positivo", F.col("price").cast("decimal(18,2)") <= 0),
        ("ts_negativo", F.col("ts").cast("long") < 0),
    ]
    validos, rejeitados = separar(aplicar_regras(bruto, regras))
    tipados = validos.select(
        "_linha",
        F.col("event_id"),
        F.col("user_id").cast("long").alias("user_id"),
        F.col("product_id").cast("long").alias("product_id"),
        F.col("event_type"),
        F.col("price").cast("decimal(18,2)").alias("price"),
        F.col("ts").cast("long").alias("ts"),
    )
    com_dup = marcar_duplicatas(tipados, "event_id", "ts")
    unicos, duplicados = separar(com_dup)
    unicos = (
        unicos.withColumn("event_date", F.to_date(F.from_unixtime(F.col("ts"))))
        .withColumn("ano_mes", F.date_format(F.col("event_date"), "yyyy-MM"))
        .drop("_linha")
    )
    quarentena = rejeitados.select(
        *[F.col(c).cast("string") for c in CAMPOS_EVENTOS], "_corrompido", "motivo"
    ).unionByName(
        duplicados.select(
            *[F.col(c).cast("string") for c in CAMPOS_EVENTOS],
            F.lit(None).cast("string").alias("_corrompido"),
            "motivo",
        )
    )
    return unicos, quarentena


def silver_produtos(bruto: DataFrame) -> tuple[DataFrame, DataFrame]:
    """Valida e tipa o catálogo."""
    regras = [
        ("json_invalido", F.col("_corrompido").isNotNull()),
        *[
            (f"{c}_nulo", F.col(c).isNull() | (F.trim(F.col(c)) == ""))
            for c in ("product_id", "category", "price")
        ],
        ("product_id_nao_inteiro", ~_inteiro_valido("product_id")),
        ("price_nao_numerico", ~_decimal_valido("price")),
        ("price_nao_positivo", F.col("price").cast("decimal(18,2)") <= 0),
    ]
    validos, rejeitados = separar(aplicar_regras(bruto, regras))
    tipados = validos.select(
        "_linha",
        F.col("product_id").cast("long").alias("product_id"),
        "category",
        "brand",
        F.col("price").cast("decimal(18,2)").alias("price"),
        "title",
    )
    unicos, duplicados = separar(marcar_duplicatas(tipados, "product_id", "_linha"))
    quarentena = rejeitados.select(
        *[F.col(c).cast("string") for c in CAMPOS_PRODUTOS], "_corrompido", "motivo"
    ).unionByName(
        duplicados.select(
            *[F.col(c).cast("string") for c in CAMPOS_PRODUTOS],
            F.lit(None).cast("string").alias("_corrompido"),
            "motivo",
        )
    )
    return unicos.drop("_linha"), quarentena


def ler_jsonl(sessao: SparkSession, caminho: str, campos: Sequence[str]) -> DataFrame:
    """Lê JSON Lines como texto, guardando linhas inválidas em ``_corrompido``."""
    return (
        sessao.read.schema(esquema_texto(campos))
        .option("mode", "PERMISSIVE")
        .option("columnNameOfCorruptRecord", "_corrompido")
        # Preserva o número como escrito (ex.: "10.50"), sem passar por float.
        .option("primitivesAsString", "true")
        .json(caminho)
        .withColumn("_linha", F.monotonically_increasing_id())
    )


def ler_produtos(sessao: SparkSession, caminho: str) -> DataFrame:
    """Lê ``products.json`` (array JSON) como texto."""
    return (
        sessao.read.schema(esquema_texto(CAMPOS_PRODUTOS))
        .option("multiLine", "true")
        .option("mode", "PERMISSIVE")
        .option("columnNameOfCorruptRecord", "_corrompido")
        .option("primitivesAsString", "true")
        .json(caminho)
        .withColumn("_linha", F.monotonically_increasing_id())
    )


def gold_receita_por_categoria(eventos: DataFrame, produtos: DataFrame) -> DataFrame:
    """Mesma regra do estágio ``sql``: soma do ``price`` das compras por categoria."""
    return (
        eventos.filter(F.col("event_type") == "purchase")
        .join(produtos.select("product_id", "category"), "product_id")
        .groupBy("category")
        .agg(F.sum("price").cast("decimal(38,2)").alias("revenue"))
        .orderBy("category")
    )


def gold_funil_por_categoria(eventos: DataFrame, produtos: DataFrame) -> DataFrame:
    """Visualizações, carrinhos e compras por categoria, com as taxas de passagem."""
    contagens = (
        eventos.join(produtos.select("product_id", "category"), "product_id")
        .groupBy("category")
        .agg(
            F.sum(F.when(F.col("event_type") == "view", 1).otherwise(0)).alias("views"),
            F.sum(F.when(F.col("event_type") == "add_to_cart", 1).otherwise(0)).alias(
                "add_to_cart"
            ),
            F.sum(F.when(F.col("event_type") == "purchase", 1).otherwise(0)).alias(
                "purchases"
            ),
        )
    )

    def taxa(numerador: str, denominador: str) -> F.Column:
        return F.when(
            F.col(denominador) > 0,
            F.round(F.col(numerador) / F.col(denominador) * 100, 2),
        ).cast("decimal(9,2)")

    return contagens.select(
        "category",
        "views",
        "add_to_cart",
        "purchases",
        taxa("add_to_cart", "views").alias("pct_carrinho_sobre_views"),
        taxa("purchases", "add_to_cart").alias("pct_compra_sobre_carrinho"),
    ).orderBy("category")


def executar(
    sessao: SparkSession,
    entrada: str,
    saida: str,
    eventos: str | None = None,
    produtos: str | None = None,
) -> dict[str, int]:
    """Executa o ETL e devolve as contagens de conferência.

    ``eventos`` e ``produtos`` substituem os caminhos padrão
    ``<entrada>/events.jsonl`` e ``<entrada>/products.json`` (no S3, cada arquivo
    fica numa pasta própria em ``raw/``).
    """
    entrada = entrada.rstrip("/")
    saida = saida.rstrip("/")
    eventos_brutos = ler_jsonl(
        sessao, eventos or f"{entrada}/events.jsonl", CAMPOS_EVENTOS
    ).cache()
    produtos_brutos = ler_produtos(sessao, produtos or f"{entrada}/products.json").cache()

    eventos_silver, quarentena_eventos = silver_eventos(eventos_brutos)
    produtos_silver, quarentena_produtos = silver_produtos(produtos_brutos)
    eventos = eventos_silver.cache()
    produtos = produtos_silver.cache()

    # Silver de eventos particionada por mês: consultas por período leem menos dados.
    # Partição por dia daria cerca de 3.500 pastas com arquivos de 200 KB; por mês são
    # cerca de 115, com um arquivo cada (o repartition junta cada mês numa tarefa).
    eventos.repartition("ano_mes").write.mode("overwrite").partitionBy(
        "ano_mes"
    ).parquet(f"{saida}/silver/events")
    produtos.write.mode("overwrite").parquet(f"{saida}/silver/products")
    quarentena_eventos.write.mode("overwrite").parquet(f"{saida}/quarentena/events")
    quarentena_produtos.write.mode("overwrite").parquet(f"{saida}/quarentena/products")

    gold_receita_por_categoria(eventos, produtos).coalesce(1).write.mode(
        "overwrite"
    ).parquet(f"{saida}/gold/receita_por_categoria")
    gold_funil_por_categoria(eventos, produtos).coalesce(1).write.mode(
        "overwrite"
    ).parquet(f"{saida}/gold/funil_por_categoria")

    contagens = {
        "eventos_lidos": eventos_brutos.count(),
        "eventos_silver": eventos.count(),
        "eventos_quarentena": sessao.read.parquet(f"{saida}/quarentena/events").count(),
        "produtos_lidos": produtos_brutos.count(),
        "produtos_silver": produtos.count(),
        "produtos_quarentena": sessao.read.parquet(f"{saida}/quarentena/products").count(),
    }
    for nome in ("eventos", "produtos"):
        lidos = contagens[f"{nome}_lidos"]
        destino = contagens[f"{nome}_silver"] + contagens[f"{nome}_quarentena"]
        if lidos != destino:
            raise RuntimeError(f"{nome}: {lidos} lidos, mas {destino} gravados")
    logger.info("contagens: %s", contagens)
    return contagens


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada local e no Glue (argumentos extras do Glue são ignorados)."""
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--entrada", required=True)
    parser.add_argument("--saida", required=True)
    parser.add_argument("--eventos", default=None)
    parser.add_argument("--produtos", default=None)
    args, _ = parser.parse_known_args(argv)
    sessao = SparkSession.builder.appName("etl_mercadofacil").getOrCreate()
    sessao.conf.set("spark.sql.session.timeZone", "UTC")
    sessao.conf.set("spark.sql.sources.partitionOverwriteMode", "static")
    executar(sessao, args.entrada, args.saida, args.eventos, args.produtos)
    return 0


if __name__ == "__main__":
    _codigo = main()
    if _codigo:
        sys.exit(_codigo)
