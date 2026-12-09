"""Testes do run.sh e da CLI."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mercadofacil import cli

RAIZ = Path(__file__).resolve().parents[1]


def rodar(*argumentos: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(RAIZ / "run.sh"), *argumentos], cwd=cwd, capture_output=True, text=True
    )


@pytest.mark.parametrize(
    "argumentos",
    [
        (),
        ("desconhecido", "--input", "entrada.txt", "--output", "saida.csv"),
        ("wordcount", "--input", "entrada.txt"),
        ("wordcount", "--output", "saida.csv"),
        ("api", "--input", ".", "--port", "abc"),
    ],
)
def test_argumentos_invalidos_retornam_erro(argumentos, tmp_path):
    (tmp_path / "entrada.txt").write_text("a\n")
    assert rodar(*argumentos, cwd=tmp_path).returncode != 0


def test_entrada_inexistente_retorna_erro(tmp_path):
    resultado = rodar(
        "wordcount", "--input", "nao_existe", "--output", "s.csv", cwd=tmp_path
    )
    assert resultado.returncode != 0
    assert "entrada inexistente" in resultado.stderr


def test_todos_os_estagios_do_enunciado_sao_aceitos():
    parser = cli.criar_parser()
    nomes = "wordcount stream nosql rdd sql ml nlp dw viz pipeline".split()
    for nome in nomes:
        args = parser.parse_args([nome, "--input", "e", "--output", "s"])
        assert args.estagio == nome
    assert parser.parse_args(["api", "--input", "e"]).port == 8000


def test_sucesso_retorna_zero_e_repassa_caminhos(monkeypatch, tmp_path):
    chamadas = []
    falso = SimpleNamespace(executar=lambda e, s: chamadas.append((e, s)))
    monkeypatch.setitem(sys.modules, "mercadofacil.estagios.wordcount", falso)
    saida = tmp_path / "s.csv"
    codigo = cli.main(["wordcount", "--input", str(tmp_path), "--output", str(saida)])
    assert codigo == 0
    assert chamadas == [(tmp_path, saida)]


def test_falha_do_estagio_retorna_erro(monkeypatch, tmp_path):
    def falhar(entrada, saida):
        raise ValueError("dados inválidos")

    falso = SimpleNamespace(executar=falhar)
    monkeypatch.setitem(sys.modules, "mercadofacil.estagios.wordcount", falso)
    assert cli.main(["wordcount", "--input", str(tmp_path), "--output", "s"]) == 1
