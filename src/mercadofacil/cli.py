"""Interface de linha de comando dos estágios.

Cada estágio é um módulo em ``mercadofacil.estagios``, importado somente quando
solicitado. Assim, a falha de um estágio não afeta os demais.

Contrato dos módulos:
- estágios em geral: ``executar(entrada: Path, saida: Path) -> None``;
- ``api``: ``servir(entrada: Path, porta: int) -> None``.
"""

from __future__ import annotations

import argparse
import importlib
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

ESTAGIOS_COM_SAIDA = (
    "wordcount",
    "stream",
    "nosql",
    "rdd",
    "sql",
    "ml",
    "nlp",
    "dw",
    "viz",
    "pipeline",
)
PORTA_PADRAO = 8000

logger = logging.getLogger("mercadofacil")


def criar_parser() -> argparse.ArgumentParser:
    """Monta o parser com um subcomando por estágio."""
    parser = argparse.ArgumentParser(prog="run.sh", allow_abbrev=False)
    subcomandos = parser.add_subparsers(dest="estagio", required=True)

    for nome in ESTAGIOS_COM_SAIDA:
        estagio = subcomandos.add_parser(nome, allow_abbrev=False)
        estagio.add_argument("--input", required=True, type=Path)
        estagio.add_argument("--output", required=True, type=Path)

    api = subcomandos.add_parser("api", allow_abbrev=False)
    api.add_argument("--input", required=True, type=Path)
    api.add_argument("--port", type=int, default=PORTA_PADRAO)
    return parser


def main(argumentos: Sequence[str] | None = None) -> int:
    """Executa o estágio pedido e devolve o código de saída do processo."""
    logging.basicConfig(
        level=logging.INFO, format="[%(levelname)s] %(message)s", stream=sys.stderr
    )
    args = criar_parser().parse_args(argumentos)

    if not args.input.exists():
        logger.error("entrada inexistente: %s", args.input)
        return 1

    try:
        modulo = importlib.import_module(f"mercadofacil.estagios.{args.estagio}")
        if args.estagio == "api":
            modulo.servir(args.input, args.port)
        else:
            modulo.executar(args.input, args.output)
            logger.info("estágio %s concluído: %s", args.estagio, args.output)
    except Exception:
        logger.exception("falha no estágio %s", args.estagio)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
