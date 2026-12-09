# Bloco 1: planejamento

- **Data:** 08/12/2026
- **Ferramenta:** Claude Code (Claude Opus 5.5)

As mensagens do estudante estão transcritas. As respostas da IA estão resumidas.

## Conversa

**Estudante:**

> vamos montar um plano com base em tabelas de decisoes de recomendacoes para fazer
> esse exercico

**IA (resumo):** leu o enunciado, o gerador e a amostra. Apresentou tabelas com a
recomendação, a alternativa e o motivo para cada estágio e para a nuvem, além de 16
blocos de execução. Apontou que o README citava uma regra de uso de IA ausente do início
do documento e perguntou qual era essa regra.

**Estudante (resumo):** respondeu que não havia outra regra de uso de IA e pediu para
seguir com o plano.

**IA (resumo):** seguiu com as recomendações das tabelas e produziu o planejamento, o
desenho de arquitetura e este registro.

## Decisões adotadas

- Structured Streaming em vez de Kafka no estágio `stream`.
- Modelo de documentos próprio em vez de MongoDB no estágio `nosql`.
- Servidor HTTP da biblioteca padrão em vez de FastAPI no estágio `api`.
- Bucket criado pela AWS CLI, acionada pelo Terraform.
