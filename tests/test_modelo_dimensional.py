"""Executa o DDL e a consulta de docs/modelo-dimensional.sql no SQLite, com a amostra."""

import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
AMOSTRA = RAIZ / "data/amostra"
TIPOS = {"view": 1, "add_to_cart": 2, "purchase": 3}


def test_ddl_e_consulta_conferem_com_a_amostra():
    texto = (RAIZ / "docs/modelo-dimensional.sql").read_text(encoding="utf-8")
    ddl, consulta = texto.split("-- Pergunta de negócio", 1)
    consulta = consulta[consulta.index("SELECT") :]
    banco = sqlite3.connect(":memory:")
    banco.executescript(ddl)

    produtos = json.loads((AMOSTRA / "products.json").read_text())
    for sk, p in enumerate(produtos, start=1):
        banco.execute(
            "INSERT INTO dim_produto VALUES (?,?,?,?,?,?,?,?,?)",
            (sk, p["product_id"], p["title"], p["brand"], p["category"], p["price"], "2024-01-01", None, True),
        )
    sk_produto = {p["product_id"]: sk for sk, p in enumerate(produtos, start=1)}
    for tipo, sk in TIPOS.items():
        banco.execute("INSERT INTO dim_tipo_evento VALUES (?,?,?)", (sk, tipo, sk))

    esperado: dict[str, Decimal] = defaultdict(Decimal)
    usuarios: dict[int, int] = {}
    datas = set()
    for linha in (AMOSTRA / "events.jsonl").read_text().splitlines():
        e = json.loads(linha)
        dt = datetime.fromtimestamp(e["ts"], tz=timezone.utc)
        sk_data = int(dt.strftime("%Y%m%d"))
        if sk_data not in datas:
            datas.add(sk_data)
            banco.execute(
                "INSERT INTO dim_data VALUES (?,?,?,?,?,?,?,?)",
                (sk_data, dt.date().isoformat(), dt.year, (dt.month - 1) // 3 + 1, dt.month,
                 dt.day, dt.isoweekday() % 7 + 1, dt.weekday() >= 5),
            )
        if e["user_id"] not in usuarios:
            usuarios[e["user_id"]] = len(usuarios) + 1
            banco.execute("INSERT INTO dim_usuario VALUES (?,?,?)", (usuarios[e["user_id"]], e["user_id"], None))
        receita = e["price"] if e["event_type"] == "purchase" else 0
        banco.execute(
            "INSERT INTO fato_evento VALUES (?,?,?,?,?,?,?,?,?)",
            (e["event_id"], sk_data, usuarios[e["user_id"]], sk_produto[e["product_id"]],
             TIPOS[e["event_type"]], e["ts"], e["price"], receita, 1),
        )
        if e["event_type"] == "purchase":
            categoria = next(p["category"] for p in produtos if p["product_id"] == e["product_id"])
            esperado[categoria] += Decimal(str(e["price"]))

    linhas = banco.execute(consulta).fetchall()
    assert linhas, "a consulta não devolveu linhas"
    receitas: dict[str, Decimal] = defaultdict(Decimal)
    for categoria, *_, receita in linhas:
        receitas[categoria] += Decimal(str(receita)).quantize(Decimal("0.01"))
    assert {c: v for c, v in receitas.items() if v} == {c: v.quantize(Decimal("0.01")) for c, v in esperado.items()}
    eventos = sum(l[3] + l[4] + l[5] for l in linhas)
    assert eventos == 60
