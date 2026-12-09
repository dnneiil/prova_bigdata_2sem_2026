"""Estágio ``ml``: árvore de decisão para prever a compra (``converteu``)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

from mercadofacil.arquivos import escrever_json

# event_type_idx fica de fora: ele revela o rótulo (vazamento de dados).
FEATURES = ["price", "price_ratio", "user_bucket"]
ROTULO = "converteu"


def avaliar(entrada: Path) -> float:
    """Treina o modelo na configuração exigida e devolve a acurácia de teste."""
    dados = pd.read_parquet(entrada)
    X = dados[FEATURES]
    y = dados[ROTULO]
    X_treino, X_teste, y_treino, y_teste = train_test_split(
        X, y, test_size=0.3, random_state=42, shuffle=True
    )
    modelo = DecisionTreeClassifier(random_state=42).fit(X_treino, y_treino)
    return round(float(accuracy_score(y_teste, modelo.predict(X_teste))), 4)


def executar(entrada: Path, saida: Path) -> None:
    """Grava ``{"accuracy": <float>}`` em ``saida``."""
    escrever_json(saida, {"accuracy": avaliar(entrada)})
