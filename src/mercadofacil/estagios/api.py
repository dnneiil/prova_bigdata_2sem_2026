"""Estágio ``api``: serviço HTTP de consulta aos resultados do pipeline.

Usa ``ThreadingHTTPServer`` da biblioteca padrão: cada requisição é atendida em
uma thread própria. Os arquivos são lidos uma vez, na inicialização, e o serviço
só faz leituras em memória.
"""

from __future__ import annotations

import csv
import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

logger = logging.getLogger("mercadofacil")

ARQUIVOS = (
    "revenue_by_category.csv",
    "top_categories.csv",
    "dashboard_dataset.csv",
    "pipeline_summary.json",
)
PREFIXO_CATEGORIA = "/receita-por-categoria/"


def _ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def carregar_dados(entrada: Path) -> dict[str, Any]:
    """Lê os arquivos de resultado e prepara as respostas."""
    faltantes = [nome for nome in ARQUIVOS if not (entrada / nome).is_file()]
    if faltantes:
        raise FileNotFoundError(f"arquivos ausentes em {entrada}: {faltantes}")
    receitas = sorted(
        (
            {"category": linha["category"], "revenue": linha["revenue"]}
            for linha in _ler_csv(entrada / "revenue_by_category.csv")
        ),
        key=lambda item: item["category"],
    )
    top = sorted(
        (
            {
                "category": linha["category"],
                "revenue": linha["revenue"],
                "rank": int(linha["rank"]),
                "pct_share": linha["pct_share"],
            }
            for linha in _ler_csv(entrada / "dashboard_dataset.csv")
        ),
        key=lambda item: item["rank"],
    )
    resumo = json.loads((entrada / "pipeline_summary.json").read_text(encoding="utf-8"))
    return {
        "receitas": receitas,
        "por_categoria": {item["category"]: item for item in receitas},
        "top": top,
        "resumo": resumo,
    }


def resolver(dados: dict[str, Any], caminho: str) -> tuple[int, Any]:
    """Devolve o status e o corpo de um ``GET`` em ``caminho``."""
    if caminho == "/health":
        return HTTPStatus.OK, {"status": "ok"}
    if caminho == "/receita-por-categoria":
        return HTTPStatus.OK, dados["receitas"]
    if caminho.startswith(PREFIXO_CATEGORIA) and len(caminho) > len(PREFIXO_CATEGORIA):
        categoria = unquote(caminho[len(PREFIXO_CATEGORIA) :])
        item = dados["por_categoria"].get(categoria)
        if item is None:
            return HTTPStatus.NOT_FOUND, {"erro": f"categoria não encontrada: {categoria}"}
        return HTTPStatus.OK, item
    if caminho == "/top-categorias":
        return HTTPStatus.OK, dados["top"]
    if caminho == "/resumo":
        return HTTPStatus.OK, dados["resumo"]
    return HTTPStatus.NOT_FOUND, {"erro": f"caminho não encontrado: {caminho}"}


def criar_handler(dados: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    """Cria a classe que atende as requisições com os dados já carregados."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _responder(self, status: int, corpo: Any, com_corpo: bool = True) -> None:
            conteudo = json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(conteudo)))
            if status == HTTPStatus.METHOD_NOT_ALLOWED:
                self.send_header("Allow", "GET")
            self.end_headers()
            if com_corpo:
                self.wfile.write(conteudo)

        def do_GET(self) -> None:  # noqa: N802 (nome exigido pela biblioteca)
            status, corpo = resolver(dados, urlsplit(self.path).path)
            self._responder(status, corpo)

        def _nao_permitido(self, com_corpo: bool = True) -> None:
            self._responder(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"erro": f"método não permitido: {self.command}"},
                com_corpo,
            )

        def do_HEAD(self) -> None:  # noqa: N802
            self._nao_permitido(com_corpo=False)

        do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _nao_permitido

        def log_message(self, formato: str, *args: Any) -> None:
            logger.info("api: %s - %s", self.address_string(), formato % args)

    return Handler


def criar_servidor(entrada: Path, porta: int, host: str = "0.0.0.0") -> ThreadingHTTPServer:
    """Carrega os dados e cria o servidor, sem iniciar o atendimento."""
    servidor = ThreadingHTTPServer((host, porta), criar_handler(carregar_dados(entrada)))
    servidor.daemon_threads = True
    return servidor


def servir(entrada: Path, porta: int) -> None:
    """Atende requisições em ``0.0.0.0:porta`` até o processo ser encerrado."""
    servidor = criar_servidor(entrada, porta)
    logger.info("api: escutando em 0.0.0.0:%d", porta)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        logger.info("api: encerrada")
    finally:
        servidor.server_close()
