# API de consulta

Serviço HTTP local, somente leitura, sobre as saídas do pipeline. Código em
[`src/mercadofacil/estagios/api.py`](../src/mercadofacil/estagios/api.py) e testes
em [`tests/test_pipeline_api.py`](../tests/test_pipeline_api.py).

## Como subir

```bash
# 1. Gerar as saídas numa pasta
O=saida
./run.sh sql      --input data/amostra --output $O/revenue_by_category.csv
./run.sh dw       --input $O/revenue_by_category.csv --output $O/top_categories.csv
./run.sh viz      --input $O/top_categories.csv --output $O/dashboard_dataset.csv
./run.sh pipeline --input data/amostra --output $O/pipeline_summary.json

# 2. Subir a API (porta padrão 8000), em primeiro plano
./run.sh api --input $O --port 8000

# No Docker
docker build -t mercadofacil .
docker run --rm -p 8000:8000 mercadofacil bash -c '...passos acima...; ./run.sh api --input saida'
```

- Escuta em `0.0.0.0`, na porta de `--port` (padrão `8000`).
- Na inicialização, lê `revenue_by_category.csv`, `top_categories.csv`,
  `dashboard_dataset.csv` e `pipeline_summary.json`. Se algum faltar, encerra com
  código diferente de 0 e informa os arquivos ausentes.
- Não escreve nada. Para servir novos resultados, reinicie o serviço.
- Fica pronta em cerca de 2 s no container (medido com `/health`).
- Encerre com `Ctrl+C` (ou `SIGTERM` no container).

## Contrato

Todas as respostas são JSON em UTF-8 (`Content-Type: application/json; charset=utf-8`),
com chaves ordenadas.

| Método e caminho | Status | Corpo |
|---|---|---|
| `GET /health` | 200 | `{"status": "ok"}` |
| `GET /receita-por-categoria` | 200 | lista de `{"category", "revenue"}`, ordenada por `category` |
| `GET /receita-por-categoria/{categoria}` | 200 / 404 | `{"category", "revenue"}`, ou `{"erro": ...}` se a categoria não existir |
| `GET /top-categorias` | 200 | lista de `{"category", "pct_share", "rank", "revenue"}`, ordenada por `rank` |
| `GET /resumo` | 200 | conteúdo de `pipeline_summary.json` |

Tipos: `revenue` e `pct_share` são texto com 2 casas (`"885.52"`), e `rank` é inteiro.
A categoria do caminho aceita codificação de URL (`%C3%A7` etc.). A query string é ignorada.

### Erros

| Situação | Status | Corpo |
|---|---|---|
| Caminho inexistente | 404 | `{"erro": "caminho não encontrado: /x"}` |
| Categoria inexistente | 404 | `{"erro": "categoria não encontrada: brinquedos"}` |
| Método diferente de `GET` (`POST`, `PUT`, `DELETE`, `PATCH`, `OPTIONS`, `HEAD`) | 405 | `{"erro": "método não permitido: POST"}` e cabeçalho `Allow: GET` (no `HEAD`, sem corpo) |

## Exemplos (resultados reais da amostra)

```bash
$ curl -s localhost:8000/health
{"status": "ok"}

$ curl -s localhost:8000/receita-por-categoria
[{"category": "eletronicos", "revenue": "679.58"}, {"category": "livros", "revenue": "885.52"}, {"category": "moda", "revenue": "251.16"}]

$ curl -s localhost:8000/receita-por-categoria/livros
{"category": "livros", "revenue": "885.52"}

$ curl -s -w ' %{http_code}\n' localhost:8000/receita-por-categoria/brinquedos
{"erro": "categoria não encontrada: brinquedos"} 404

$ curl -s localhost:8000/top-categorias
[{"category": "livros", "pct_share": "48.76", "rank": 1, "revenue": "885.52"}, {"category": "eletronicos", "pct_share": "37.42", "rank": 2, "revenue": "679.58"}, {"category": "moda", "pct_share": "13.83", "rank": 3, "revenue": "251.16"}]

$ curl -s -X POST -w ' %{http_code}\n' localhost:8000/health
{"erro": "método não permitido: POST"} 405

$ curl -s localhost:8000/resumo
{"categorias_ranqueadas": ["livros", "eletronicos", "moda"], "event_counts": {"add_to_cart": 14, "purchase": 6, "view": 40}, "ml_accuracy": 0.9444, ...}
```

## Concorrência

O servidor é um `ThreadingHTTPServer`: cada conexão é atendida numa thread. Os dados
ficam em memória e nunca são alterados depois da carga, então não há trava. O teste
`test_api_concorrente` envia 64 requisições a partir de 16 threads e confere que
todas recebem `200` com o mesmo corpo.
