"""Estágio ``sql``: receita por categoria com Spark SQL."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from mercadofacil.arquivos import escrever_csv
from mercadofacil.sessao_spark import criar_sessao

# DECIMAL(38, 2): os preços têm 2 casas, então a soma é exata.
CONSULTA = """
SELECT p.category AS category,
       SUM(CAST(e.price AS DECIMAL(38, 2))) AS revenue
FROM eventos AS e
JOIN produtos AS p
  ON e.product_id = p.product_id
WHERE e.event_type = 'purchase'
GROUP BY p.category
ORDER BY p.category
"""


def receita_por_categoria(entrada: Path) -> list[tuple[str, Decimal]]:
    """Junta eventos e produtos e soma a receita das compras por categoria."""
    sessao = criar_sessao("sql")
    sessao.read.parquet(str(entrada / "events.parquet")).createOrReplaceTempView(
        "eventos"
    )
    sessao.read.parquet(str(entrada / "products.parquet")).createOrReplaceTempView(
        "produtos"
    )
    linhas = sessao.sql(CONSULTA).collect()
    return [(linha["category"], linha["revenue"]) for linha in linhas]


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``category,revenue`` em ``saida``."""
    if not entrada.is_dir():
        raise NotADirectoryError(f"a entrada do sql deve ser um diretório: {entrada}")
    linhas = [
        (categoria, f"{receita:.2f}")
        for categoria, receita in receita_por_categoria(entrada)
    ]
    escrever_csv(saida, ["category", "revenue"], linhas)
