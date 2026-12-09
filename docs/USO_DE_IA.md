# Relatório de uso de IA

## Ferramenta e forma de uso

- **Ferramenta:** Claude Code, com o modelo Claude Opus 5.5.
- **Papel da IA:** analisar o enunciado, propor decisões e escrever código, testes e
  documentos.
- **Papel do estudante:** definir o modo de trabalho, autorizar cada bloco, revisar as
  alterações e fazer os commits.

## Registro por bloco

| Bloco | Data | O que a IA produziu | Decisão do estudante | Verificação feita | Registro |
|---|---|---|---|---|---|
| 1. Planejamento | 08/12/2026 | Tabelas de decisão, `planejamento.md` e desenho de arquitetura | Pediu o plano em tabelas de decisão e mandou seguir com ele | Seções conferidas com o enunciado e imagem inspecionada pela IA | [`ia/01-planejamento.md`](ia/01-planejamento.md) |
| 2. Ambiente e interface | 08/12/2026 | `Dockerfile`, `run.sh`, CLI, base comum, testes e entrada em `DECISOES.md` | Autorizou o bloco e pediu a inclusão das respostas no planejamento | 13 testes no container sem rede, em três modos | [`ia/02-ambiente.md`](ia/02-ambiente.md) |
| 3. `wordcount` | 08/12/2026 | Estágio, testes e entrada em `DECISOES.md` | Autorizou o bloco | 18 testes no container sem rede e medição com 250 mil linhas | [`ia/03-wordcount.md`](ia/03-wordcount.md) |
| 4 a 11. `stream`, `nosql`, `rdd`, `sql`, `ml`, `nlp`, `dw`, `viz`, `pipeline`, `api` | 09/12/2026 | Estágios, testes e entradas em `DECISOES.md` | Autorizou os blocos restantes em sequência, por causa do prazo | Testes no container sem rede; todos os estágios executados na amostra e em escala; API testada pelo `run.sh` | [`ia/04-estagios-nuvem-docs.md`](ia/04-estagios-nuvem-docs.md) |
| 12 e 13. ETL local e Terraform | 09/12/2026 | Job PySpark, testes com registros defeituosos, `.tf`, scripts e `REGRAS_SILVER.md` | Idem | Testes do ETL, ETL completo sobre 5 milhões de eventos, `terraform fmt -check` e `validate` | [`ia/04-estagios-nuvem-docs.md`](ia/04-estagios-nuvem-docs.md) |
| 15 e 16. Documentação | 09/12/2026 | `fundamentos.md`, modelo dimensional, `visualizacao.md`, `analise.md`, `api.md`, `nuvem.md` e gráficos | Idem | DDL e consulta executados no SQLite; números tirados das execuções | [`ia/04-estagios-nuvem-docs.md`](ia/04-estagios-nuvem-docs.md) |

## Erros e limitações da IA

| Bloco | Problema | Como foi percebido | Correção |
|---|---|---|---|
| 2 | O primeiro `Dockerfile` não resolvia o nome da máquina sem rede | Teste do Spark com `--network none` | Inclusão do `libnss-myhostname` |
| 2 | O Spark não iniciava com `--user 1000` | Teste nesse modo | Criação do usuário 1000 na imagem |
| 4-16 | Arquivo `aws-lab/.gitignore` sobrescrito por um vazio | Revisão da listagem de arquivos | Preenchido com as regras de proteção |
| 4-16 | Execução na AWS não feita pela IA (sem acesso ao Lab) | Limitação do ambiente | Comandos e scripts preparados; o estudante executa e tira os prints |
