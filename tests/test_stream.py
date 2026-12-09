"""Testes do estágio stream."""

import json
from collections import Counter

from estagios_util import AMOSTRA, rodar_estagio

from mercadofacil.estagios import stream


def test_amostra_confere_com_contagem_em_lote(tmp_path):
    saida = tmp_path / "event_counts.csv"
    resultado = rodar_estagio("stream", AMOSTRA / "events.jsonl", saida)
    assert resultado.returncode == 0, resultado.stderr
    eventos = [json.loads(l) for l in (AMOSTRA / "events.jsonl").read_text().splitlines()]
    esperado = sorted(Counter(e["event_type"] for e in eventos).items())
    linhas = "".join(f"{tipo},{n}\n" for tipo, n in esperado)
    assert saida.read_text() == "event_type,count\n" + linhas
    assert "4 microlotes" in resultado.stderr


def test_produtor_divide_sem_perder_linhas(tmp_path):
    entrada = tmp_path / "e.jsonl"
    entrada.write_text("".join(f'{{"n": {i}}}\n' for i in range(10)))
    pasta = tmp_path / "chegada"
    pasta.mkdir()
    assert stream.produzir_lotes(entrada, pasta, num_lotes=3) == 3
    linhas = [l for f in sorted(pasta.iterdir()) for l in f.read_text().splitlines()]
    assert linhas == entrada.read_text().splitlines()


def test_contagem_acumulada_entre_microlotes(tmp_path):
    entrada = tmp_path / "e.jsonl"
    tipos = ["view"] * 5 + ["purchase"] * 2 + ["add_to_cart"] * 3
    entrada.write_text(
        "".join(json.dumps({"event_id": str(i), "event_type": t}) + "\n" for i, t in enumerate(tipos))
    )
    assert stream.contar_em_fluxo(entrada) == [("add_to_cart", 3), ("purchase", 2), ("view", 5)]
