# Planejamento do projeto

> Versão inicial, escrita antes da implementação. O que mudar durante o projeto
> será registrado na última seção.

## 1. Problema de negócio

A MercadoFacil registra visualizações, adições ao carrinho, compras, catálogo e
avaliações em arquivos separados e de formatos diferentes. Hoje não há um caminho
único e reproduzível que transforme esses arquivos em respostas para as áreas de
negócio:

| Quem decide | Pergunta | Decisão que fica ruim sem os dados |
|---|---|---|
| Comercial | Quais categorias geram mais receita e qual a participação de cada uma? | Investir na categoria com mais produtos, e não na que fatura mais |
| Produto | Em que etapa, da visualização à compra, cada categoria perde clientes? | Buscar mais visitas quando a perda pode estar no carrinho |
| Atendimento | O texto das avaliações indica satisfação ou insatisfação? | Agir só depois que a nota do produto já caiu |
| Dados | É possível prever a compra com os atributos disponíveis? | Adotar um modelo que não supera um palpite simples |

A amostra ilustra o primeiro caso: eletrônicos tem mais produtos (4, contra 3 de
livros), mas livros tem mais receita (R$ 885,52, contra R$ 679,58).

## 2. Objetivos

| # | Objetivo | Como medir |
|---|---|---|
| O1 | Executar os 11 estágios pela mesma interface | 11 de 11 funcionam com `./run.sh` no container, sem rede |
| O2 | Produzir resultados reproduzíveis | Duas execuções sobre a amostra geram arquivos idênticos |
| O3 | Processar o dataset em escala | 5 milhões de eventos processados, com Glue Job em `SUCCEEDED` |
| O4 | Não perder registros em silêncio | Linhas lidas = linhas na silver + linhas na quarentena |
| O5 | Disponibilizar os resultados para consulta | API responde em `/health` em até 30 segundos |
| O6 | Avaliar o modelo com honestidade | Acurácia comparada com a da classe majoritária |
| O7 | Não deixar recursos ativos na nuvem | `terraform destroy` concluído ao fim de cada sessão |
| O8 | Conhecer o tempo e o custo do processamento | Duração do Glue Job e custo por execução (DPUs × horas × preço), mais S3 e Athena |

O indicador principal é o O4: nenhum registro perdido. As metas de tempo e custo
serão definidas após a primeira medição no Glue, pois ainda não há referência.

## 3. Dados e fontes

A fonte é o `gerar_dados.py`, determinístico, com seed 42. Os dados são sintéticos.

| Conjunto | Formato | Amostra | Escala (padrão) | Uso |
|---|---|---:|---:|---|
| Eventos | JSONL e Parquet | 60 | 5.000.000 | `stream`, `rdd`, `sql`, nuvem |
| Produtos | JSON e Parquet | 10 | 250.000 | `nosql`, `sql`, nuvem |
| Avaliações | JSONL | 15 | 1.250.000 | `nlp` |
| Títulos | TXT | 10 | 250.000 | `wordcount` |
| Features | Parquet | 60 | 5.000.000 | `ml` |

As quantidades em escala foram calculadas pelas regras do gerador e serão
conferidas após a geração.

Ritmo de crescimento esperado no negócio real:

| Ritmo | Conjuntos | Consequência |
|---|---|---|
| Todo dia | Eventos e features (uma linha por evento) | Concentram armazenamento e processamento |
| Mais lento | Avaliações | Podem ser processadas com menos frequência |
| Quase estável | Produtos e títulos | Podem ser recarregados por inteiro |

No gerador, tudo é criado de uma vez e o catálogo cresce com o volume (1 produto a
cada 20 eventos).

Características que afetam o projeto:

- **Poucas compras na amostra:** são 6 em 60 eventos, com 3 das 5 categorias
  possíveis. Ela serve para validar regras, não para concluir algo sobre o negócio.
- **Datas futuras:** há um evento por minuto a partir de 01/01/2024. Com 5 milhões,
  a série chega a 2033. Uma regra que rejeitasse datas futuras descartaria dados
  legítimos deste dataset.
- **Dados limpos:** o gerador não cria registros inválidos. A validação será
  testada com registros defeituosos criados nos testes.

## 4. Ferramentas de Big Data

| Ferramenta | Onde | Por que neste projeto |
|---|---|---|
| MapReduce em Python | `wordcount` | Deixa split, map, combine, shuffle e reduce visíveis sem manter um cluster Hadoop para 10 títulos |
| Spark Structured Streaming | `stream` | Mantém a contagem acumulada entre microlotes. O Kafka exigiria um broker dentro do container sem rede |
| Modelo de documentos | `nosql` | Cada produto é lido inteiro e a contagem usa um único campo, sem junções |
| Spark RDD | `rdd` | `reduceByKey` soma por usuário antes do shuffle |
| Spark SQL | `sql` | Expressa em SQL a junção de eventos com o catálogo, bem menor |
| scikit-learn | `ml` | Definido pelo contrato do estágio |
| Amazon S3 | Nuvem | Separa armazenamento e processamento: os dados permanecem quando o job termina |
| AWS Glue | Nuvem | Executa PySpark sem cluster permanente, adequado a sessões de cerca de 4 horas |
| Glue Data Catalog e Athena | Nuvem | Consultam a gold com SQL, sem carregar os dados em um banco |
| Terraform | Nuvem | Permite destruir e recriar a infraestrutura a cada sessão |

`nlp`, `dw`, `viz` e `api` usam a biblioteca padrão do Python: tratam de 3 a 15
linhas na amostra, e iniciar o Spark custaria mais que o próprio processamento.

## 5. Arquitetura

![Arquitetura da plataforma de dados da MercadoFacil](img/arquitetura.png)

Fonte editável: [`img/arquitetura.excalidraw`](img/arquitetura.excalidraw), que pode
ser aberta em <https://excalidraw.com>.

### Decisões de desenho

1. **Dois ambientes com a mesma origem.** O container valida as regras na amostra. A
   nuvem aplica a regra de receita por categoria ao dataset em escala. O fluxo local
   não depende da AWS.
2. **Três camadas na nuvem.** A `raw` guarda o original e permite reprocessar. A
   `silver` guarda dados tipados e validados. A `gold` guarda agregados prontos para
   consulta.
3. **Quarentena separada.** Registros rejeitados ficam guardados com o motivo, o que
   permite auditar e corrigir a origem.
4. **Um único script de ETL.** O mesmo job roda no Glue e no container. Como o Glue
   4.0 usa Spark 3.3 e o container usa 3.5.1, o código ficará restrito a recursos
   disponíveis nos dois.
5. **API sobre arquivos prontos.** Ela lê os resultados ao iniciar e não recalcula
   nada. A resposta é rápida, mas novos resultados exigem reiniciar o serviço.

## 6. Riscos

| Risco | Probabilidade | Impacto | Prevenção ou plano B |
|---|---|---|---|
| Sessão ou credenciais do Learner Lab expirarem | Alta | Alto | Validar o job localmente e começar com volume pequeno |
| Glue falhar ou ser bloqueado no Lab | Média | Alto | Executar o mesmo job no container e registrar a limitação |
| SCP bloquear a criação nativa do bucket | Certa | Alto | Criar e remover o bucket com a AWS CLI, acionada pelo Terraform |
| Faltar memória ao gerar 5 milhões de eventos | Média | Médio | Gerar um formato por vez e aumentar o volume aos poucos |
| Código funcionar no Spark 3.5 e falhar no 3.3 | Média | Alto | Evitar recursos recentes e executar cedo no Glue |
| Arredondamento diferir do esperado | Média | Alto | Somar valores monetários de forma exata e formatar só na saída |
| Imagem Docker deixar de construir | Baixa | Muito alto | Fixar a versão do Debian e as bibliotecas e testar sem rede |
| Credenciais irem para o repositório | Baixa | Muito alto | Usar `.gitignore` e revisar os arquivos antes de cada commit |
| Recursos continuarem ativos na AWS | Média | Médio | Executar `terraform destroy` ao fim de cada sessão |

## 7. Cronograma

As etapas são sequenciais e cada uma termina com testes, revisão e commit.

| Etapa | Entrega | Critério de conclusão |
|---:|---|---|
| 1 | Planejamento e arquitetura | Este documento revisado |
| 2 | `Dockerfile`, `run.sh` e base do código | Imagem construída e interface testada sem rede |
| 3 | `wordcount` | Saída e empates conferidos |
| 4 | `nosql` | Contagem e round-trip testados |
| 5 | `stream` | Contagem acumulada em vários microlotes |
| 6 | `rdd` | Receita por usuário conferida |
| 7 | `sql`, `dw` e `viz` | Encadeamento conferido |
| 8 | `ml` | Métrica reproduzida em execuções repetidas |
| 9 | `nlp` | Sentimentos e empates conferidos |
| 10 | `pipeline` | Resumo com as chaves exigidas |
| 11 | `api` | Respostas, erros e concorrência testados |
| 12 | ETL silver e gold local | Dados limpos e defeituosos testados |
| 13 | Terraform | `fmt`, `validate` e `plan` sem erros |
| 14 | Execução no Learner Lab | Seis evidências e `destroy` concluído |
| 15 | Fundamentos e modelo dimensional | Contas conferidas e DDL executado |
| 16 | Visualização, análise e revisão final | Tudo executado novamente no container |

## 8. Planejado e realizado

| Planejado | Realizado | Motivo |
|---|---|---|
| Uma etapa por vez, com revisão e commit entre etapas | Etapas 1 a 3 assim; etapas 4 a 16 implementadas em sequência num mesmo dia, com um commit sugerido por etapa | Prazo de entrega |
| Raw no S3 com os arquivos lado a lado | Uma pasta por arquivo em `raw/` (`raw/events/`, `raw/products/`...) | Cada pasta pode virar uma tabela externa no Athena; com os arquivos misturados, uma tabela sobre `raw/` leria todos |
| Gold com receita por categoria | Gold com receita por categoria e funil por categoria | O funil responde à pergunta de Produto (seção 1) |
| Silver de eventos sem organização definida | Silver particionada por mês (`ano_mes`), um arquivo por partição | Permite comparar no Athena com a raw em JSON. A primeira versão particionava por dia: com 9,5 anos de dados, eram cerca de 3.500 pastas e o ETL local passou de 10 minutos sem terminar |
| O1, O2, O4 e O6 medidos | 11 de 11 estágios executam no container sem rede; ML idêntico em duas execuções; ETL confere lidos = silver + quarentena; modelo comparado à classe majoritária (`analise.md`) | |
| O3, O5, O7 e O8 | O5 medido (API pronta em 2 s). O3, O7 e O8 dependem da execução no Learner Lab | A IA não tem acesso à AWS; os comandos estão em `aws-lab/nuvem.md` |
| Desenho de arquitetura | Sem mudança: o desenho de 08/12 já tinha raw, silver, gold, quarentena, crawler, Athena e API | |
| `gerar_dados.py` como fonte reproduzível | A cópia de trabalho do gerador tinha um erro de sintaxe (docstring sem fechamento). O dataset em escala foi gerado com uma cópia corrigida, conferida contra a amostra byte a byte; o arquivo do repositório está correto | Arquivo de referência não pode ser alterado |
