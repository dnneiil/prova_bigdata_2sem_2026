"""Testes do estágio wordcount."""

import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from mercadofacil.estagios import wordcount

RAIZ = Path(__file__).resolve().parents[1]

# Contagem esperada para os 10 títulos de data/amostra/titles.txt.
ESPERADO_AMOSTRA = """word,count
premium,4
umbrella,4
camiseta,3
livro,3
tenis,3
ultra,3
acme,2
globex,2
basico,1
initech,1
mega,1
monitor,1
soylent,1
super,1
"""


def test_amostra_pelo_run_sh(tmp_path):
    entrada = RAIZ / "data/amostra/titles.txt"
    resultado = subprocess.run(
        [RAIZ / "run.sh", "wordcount", "--input", entrada, "--output", "wordcount.csv"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert (tmp_path / "wordcount.csv").read_bytes() == ESPERADO_AMOSTRA.encode()


def test_preserva_maiusculas_acentos_e_pontuacao(tmp_path):
    entrada = tmp_path / "t.txt"
    entrada.write_text("Fone fone  fone,\tmaçã\r\n\nfone maçã", encoding="utf-8")
    assert wordcount.contar_palavras(entrada) == [
        ("fone", 2),
        ("maçã", 2),
        ("Fone", 1),
        ("fone,", 1),
    ]


def test_arquivo_vazio_gera_so_cabecalho(tmp_path):
    entrada = tmp_path / "t.txt"
    entrada.touch()
    wordcount.executar(entrada, tmp_path / "s.csv")
    assert (tmp_path / "s.csv").read_text() == "word,count\n"


@given(
    texto=st.text(alphabet="aBç \t\r\n", max_size=60),
    num_splits=st.integers(min_value=1, max_value=9),
)
def test_splits_nao_perdem_nem_repetem_linhas(texto, num_splits):
    """Vale para qualquer corte, inclusive no meio de um caractere acentuado."""
    with tempfile.TemporaryDirectory() as pasta:
        entrada = Path(pasta) / "t.txt"
        entrada.write_bytes(texto.encode("utf-8"))
        linhas = [
            linha
            for split in wordcount.dividir(entrada, num_splits)
            for linha in wordcount.ler_split(split)
        ]
    assert "".join(linhas) == texto


def test_map_combine_shuffle_reduce_em_memoria(tmp_path):
    entrada = tmp_path / "t.txt"
    entrada.write_text("a b a\nb c\na\n")
    splits = wordcount.dividir(entrada, 3)
    grupos = wordcount.embaralhar([wordcount.tarefa_map(s) for s in splits])
    palavras = [palavra for grupo in grupos for palavra in grupo]
    assert len(palavras) == len(set(palavras)), "palavra em mais de um reducer"
    totais = dict(par for grupo in grupos for par in wordcount.tarefa_reduce(grupo))
    assert totais == Counter("a b a b c a".split())
