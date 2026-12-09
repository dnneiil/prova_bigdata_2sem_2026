"""Testes do ambiente, da escrita de arquivos e da sessão Spark."""

import os
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from mercadofacil.arquivos import escrever_csv, escrever_json

RAIZ = Path(__file__).resolve().parents[1]


def test_versoes_do_ambiente():
    assert sys.version_info[:2] == (3, 10)
    java = subprocess.run(["java", "-version"], capture_output=True, text=True)
    assert 'version "17.' in java.stderr
    requisitos = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
    fixados = re.findall(r"^([\w-]+)==(\S+)", requisitos, flags=re.M)
    assert fixados
    for pacote, esperado in fixados:
        assert version(pacote) == esperado


def test_csv_utf8_com_quebra_unix(tmp_path):
    caminho = tmp_path / "nova" / "s.csv"
    escrever_csv(caminho, ["nome", "valor"], [["maçã", "1.50"], ["a,b", "2.00"]])
    assert caminho.read_bytes() == 'nome,valor\nmaçã,1.50\n"a,b",2.00\n'.encode()


def test_json_utf8_com_chaves_ordenadas(tmp_path):
    caminho = tmp_path / "s.json"
    escrever_json(caminho, {"b": 1, "a": "ação"})
    assert caminho.read_bytes() == '{\n  "a": "ação",\n  "b": 1\n}\n'.encode()


def test_spark_executa_python_e_le_parquet():
    """Valida JVM, processos Python e leitura de Parquet, como no run.sh."""
    codigo = (
        "from mercadofacil.sessao_spark import criar_sessao\n"
        "s = criar_sessao('teste')\n"
        "print(s.sparkContext.parallelize(range(10)).map(lambda x: x * 2).sum())\n"
        f"print(s.read.parquet({str(RAIZ / 'data/amostra/events.parquet')!r}).count())\n"
        "s.stop()\n"
    )
    ambiente = {
        **os.environ,
        "PYTHONPATH": str(RAIZ / "src"),
        "SPARK_LOCAL_IP": "127.0.0.1",
        "SPARK_LOCAL_HOSTNAME": "localhost",
    }
    resultado = subprocess.run(
        [sys.executable, "-c", codigo], env=ambiente, capture_output=True, text=True
    )
    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.split() == ["90", "60"]
