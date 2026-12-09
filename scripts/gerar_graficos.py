"""Gera os gráficos de docs/visualizacao.md a partir das saídas dos estágios.

Uso (fora do container da correção, pois o matplotlib não está no requirements.txt):
    python scripts/gerar_graficos.py --saidas <pasta_com_saidas> \
        --reviews data/amostra/reviews.jsonl --destino docs/img
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

TEXTO = "#191919"
TEXTO_SECUNDARIO = "#666666"
AZUL = "#257de0"
SENTIMENTO_CORES = {"neg": "#ec4647", "neu": "#bdbdbd", "pos": AZUL}
SENTIMENTO_NOMES = {"neg": "negativo", "neu": "neutro", "pos": "positivo"}


def _estilo(eixo: plt.Axes) -> None:
    for lado in ("top", "right"):
        eixo.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        eixo.spines[lado].set_color("#cccccc")
    eixo.tick_params(colors=TEXTO_SECUNDARIO, labelsize=10)


def grafico_receita(saidas: Path, destino: Path) -> None:
    """Receita e participação por categoria (barras horizontais, um só valor)."""
    with (saidas / "dashboard_dataset.csv").open(encoding="utf-8") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    linhas.sort(key=lambda l: int(l["rank"]), reverse=True)
    categorias = [l["category"] for l in linhas]
    receitas = [float(l["revenue"]) for l in linhas]
    fig, eixo = plt.subplots(figsize=(7, 3.2), dpi=150)
    barras = eixo.barh(categorias, receitas, color=AZUL, height=0.55)
    for barra, linha in zip(barras, linhas):
        eixo.text(
            barra.get_width() + max(receitas) * 0.01,
            barra.get_y() + barra.get_height() / 2,
            f"R$ {float(linha['revenue']):,.2f} ({linha['pct_share']}%)".replace(",", "X")
            .replace(".", ",")
            .replace("X", "."),
            va="center",
            color=TEXTO,
            fontsize=10,
        )
    eixo.set_xlim(0, max(receitas) * 1.35)
    eixo.set_xlabel("Receita de compras (R$)", color=TEXTO_SECUNDARIO)
    eixo.set_title(
        "Receita por categoria e participação no total",
        loc="left",
        color=TEXTO,
        fontsize=12,
    )
    eixo.xaxis.grid(True, color="#eeeeee")
    eixo.set_axisbelow(True)
    _estilo(eixo)
    fig.tight_layout()
    fig.savefig(destino / "receita_por_categoria.png")
    plt.close(fig)


def grafico_sentimento(saidas: Path, reviews: Path, destino: Path) -> None:
    """Distribuição do sentimento calculado em cada nota (barras empilhadas)."""
    notas = {
        r["review_id"]: int(r["rating"])
        for r in map(json.loads, reviews.read_text(encoding="utf-8").splitlines())
        if r
    }
    with (saidas / "sentiment.csv").open(encoding="utf-8") as arquivo:
        contagem = Counter(
            (notas[l["review_id"]], l["sentiment"]) for l in csv.DictReader(arquivo)
        )
    eixo_notas = [1, 2, 3, 4, 5]
    fig, eixo = plt.subplots(figsize=(7, 3.6), dpi=150)
    base = [0] * len(eixo_notas)
    for sentimento in ("neg", "neu", "pos"):
        valores = [contagem[(n, sentimento)] for n in eixo_notas]
        eixo.bar(
            [str(n) for n in eixo_notas],
            valores,
            bottom=base,
            color=SENTIMENTO_CORES[sentimento],
            edgecolor="white",
            linewidth=2,
            width=0.6,
            label=SENTIMENTO_NOMES[sentimento],
        )
        base = [b + v for b, v in zip(base, valores)]
    for posicao, total in enumerate(base):
        eixo.text(posicao, total + 0.1, str(total), ha="center", color=TEXTO, fontsize=10)
    eixo.set_xlabel("Nota (rating) dada pelo cliente", color=TEXTO_SECUNDARIO)
    eixo.set_ylabel("Avaliações", color=TEXTO_SECUNDARIO)
    eixo.set_ylim(0, max(base) + 1.5)
    eixo.set_title(
        "Sentimento calculado pelo léxico em cada nota",
        loc="left",
        color=TEXTO,
        fontsize=12,
    )
    eixo.legend(frameon=False, ncol=3, loc="upper right", labelcolor=TEXTO_SECUNDARIO)
    eixo.yaxis.grid(True, color="#eeeeee")
    eixo.set_axisbelow(True)
    _estilo(eixo)
    fig.tight_layout()
    fig.savefig(destino / "sentimento_por_nota.png")
    plt.close(fig)


def main() -> None:
    """Lê os argumentos e gera os dois PNGs."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--saidas", type=Path, required=True)
    parser.add_argument("--reviews", type=Path, required=True)
    parser.add_argument("--destino", type=Path, default=Path("docs/img"))
    args = parser.parse_args()
    args.destino.mkdir(parents=True, exist_ok=True)
    grafico_receita(args.saidas, args.destino)
    grafico_sentimento(args.saidas, args.reviews, args.destino)


if __name__ == "__main__":
    main()
