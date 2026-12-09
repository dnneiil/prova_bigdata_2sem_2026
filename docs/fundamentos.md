# Fundamentos de Big Data na MercadoFacil

Números medidos no dataset gerado por `gerar_dados.py --modo escala --seed 42`
(volume padrão de 5 milhões de eventos), em 09/12/2026, e nas execuções descritas em
`analise.md`.

## 1. Por que é um problema de Big Data

| Arquivo | Linhas | Tamanho |
|---|---:|---:|
| `events.jsonl` | 5.000.000 | 654 MB |
| `events.parquet` | 5.000.000 | 89 MB |
| `features.parquet` | 5.000.000 | 48 MB |
| `reviews.jsonl` | 1.250.000 | 150 MB |
| `products.json` | 250.000 | 35 MB |
| `products.parquet` | 250.000 | 2,5 MB |
| `titles.txt` | 250.000 | 5,2 MB |
| **Total** | | **984 MB** |

Escolhi três características, cada uma ligada a uma decisão do projeto.

### Volume: medido em bytes por evento e projetado

- Cada evento ocupa **131 bytes** em JSON Lines (654 MB / 5 milhões).
- O gerador cria **1 evento por minuto**: 5 milhões de eventos cobrem **9,5 anos**
  (01/01/2024 a 2033). Um marketplace real gera muitos eventos por segundo. A 1.000
  eventos por segundo, seriam 86,4 milhões por dia, ou **11,3 GB/dia** só em JSON.
- O cenário de custo de `aws-lab/nuvem.md` usa **1 TB por base**. Para eventos, isso
  equivale a cerca de **7,6 bilhões de eventos** (1 TB / 131 bytes).
- **Por que essa métrica:** o tempo de leitura e o custo do Athena e do S3 são
  proporcionais aos bytes, não às linhas. A métrica também mostra que o problema
  cresce de forma linear com o tráfego.
- **Consequência:** a 11,3 GB por dia, um ano soma cerca de 4 TB. Esse volume não
  cabe na memória de uma máquina e precisa ser lido em partes, em paralelo. Por isso o
  processamento é distribuído (Spark) e os dados são particionados.

### Variedade: quatro formatos e três níveis de estrutura

| Nível | Arquivos | Tratamento |
|---|---|---|
| Estruturado, colunar | `events.parquet`, `products.parquet`, `features.parquet` | Esquema embutido; leitura só das colunas usadas (`sql`, `ml`) |
| Semiestruturado | `events.jsonl` (uma linha por registro), `products.json` (array único), `reviews.jsonl` | Esquema aplicado na leitura; o array precisa de `multiLine` no Spark |
| Não estruturado | `titles.txt`, campo `text` das avaliações | Tokenização (`wordcount`, `nlp`) |

- O mesmo dado em formatos diferentes tem custos muito diferentes: o Parquet de
  eventos é **7,4 vezes menor** que o JSONL (89 MB contra 654 MB), e o de produtos é
  **14,3 vezes menor** (2,5 MB contra 35 MB).
- **Por que essa métrica:** a razão de compressão define quanto se paga por
  armazenamento e por consulta. Foi o motivo de a silver e a gold serem Parquet.

### Veracidade: confiar nos dados exige regras explícitas

- O dataset sintético é limpo: 0 registros rejeitados pela silver na amostra e em escala
  (ver `analise.md`). Em produção, os eventos vêm de vários serviços, e duplicatas por
  reenvio, preços negativos e tipos fora do domínio são esperados.
- O pipeline mede a veracidade, em vez de supô-la: **lidos = silver + quarentena** é
  conferido a cada execução, e cada rejeição tem motivo (`aws-lab/REGRAS_SILVER.md`).
- Um caso real deste dataset mostra o risco de uma regra ingênua: as datas vão até
  **2033**. Uma regra que rejeitasse datas no futuro descartaria dados legítimos.

### Velocidade (não escolhida como característica central)

O gerador escreve tudo de uma vez, sem chegada contínua. O estágio `stream` demonstra o
consumo em fluxo, mas não há como medir a taxa real de chegada nesses dados. Por isso,
não uso velocidade como argumento numérico.

## 2. Estratégia de escalabilidade

**Escolha: escalabilidade horizontal com armazenamento e processamento separados.**

- **Armazenamento:** S3 (camadas `raw`, `silver` e `gold`), que cresce sem
  provisionamento e cobra por GB armazenado.
- **Processamento:** Glue (Spark sem servidor), com workers sob demanda. Para dobrar
  o volume, aumento o número de workers, não o tamanho de uma máquina.
- **Organização física:** Parquet colunar e partição da silver por mês (`ano_mes`).
  Consultas por período leem só as partições necessárias.
- **Consulta:** Athena sobre a gold já agregada (poucas linhas), não sobre a raw.

**Medição que sustenta a escolha:** no container (2 núcleos para o Spark), o ETL completo
sobre os 5 milhões de eventos levou o tempo registrado em `analise.md`. Como o trabalho
é dividido por partição de arquivo, mais workers reduzem esse tempo quase linearmente,
até o limite do shuffle da agregação.

**Trade-offs:**

| A favor | Contra |
|---|---|
| Paga só enquanto o job roda; nada fica ligado entre execuções | Cada execução do Glue tem partida de cerca de 1 minuto, ruim para consultas interativas |
| Os dados permanecem quando o processamento termina | Mais componentes (S3, Glue, Catálogo, Athena) para configurar e proteger |
| Escala para TB trocando um número de workers | Escalar demais desperdiça: a gold tem 5 linhas, e o shuffle para agregá-la não paraleliza além disso |
| Formatos abertos (Parquet), sem dependência de um banco | Arquivos pequenos demais (muitas partições) degradam o Athena; exige compactação |

**Alternativa descartada:** escalar verticalmente uma máquina com PostgreSQL. Ela seria
mais simples até dezenas de GB, mas a carga diária de 11 GB (no cenário de 1.000
eventos/s) esgotaria o disco e o tempo de `VACUUM` e de índice, e a máquina ficaria
ligada o tempo todo.

## 3. Riscos éticos e de privacidade

| Dado | Risco | Base legal |
|---|---|---|
| `user_id` + sequência de eventos com `ts` | Perfil de comportamento e de consumo de uma pessoa identificável pelo cadastro: o que vê, quando e quanto gasta | LGPD (Lei 13.709/2018), art. 5º, I: dado pessoal inclui o que torna a pessoa *identificável*. Um ID interno ligado ao cadastro é dado pessoal |
| `revenue_by_user` | Poder de compra individual; uso para preço discriminatório | LGPD, art. 6º, IX (não discriminação) e art. 20 (direito de revisão de decisões automatizadas) |
| `text` das avaliações | Texto livre pode conter nome, telefone, endereço ou dados de saúde ("comprei para minha diabetes") | LGPD, art. 5º, II e art. 11 (dado sensível) |
| Modelo de conversão | Decisões automatizadas sobre o cliente (ofertas, preço) | LGPD, art. 20; Código de Defesa do Consumidor, art. 39 (práticas abusivas) |

**Medidas que eu adotaria:**

1. **Minimização (art. 6º, III):** a gold guarda só agregados por categoria; não há
   tabela gold por usuário. `revenue_by_user` fica restrito à camada de processamento.
2. **Pseudonimização (art. 13):** trocar `user_id` por um hash com chave secreta (HMAC)
   antes da silver, com a chave fora do data lake.
3. **Controle de acesso:** a role do analista lê só `gold/` (ver IAM em
   `aws-lab/nuvem.md`); a raw é acessível só ao job.
4. **Criptografia:** SSE-S3 no bucket (ativada no Terraform) e HTTPS em trânsito.
5. **Retenção:** regra de ciclo de vida no S3 apagando a raw após o prazo da finalidade
   (por exemplo, 13 meses), conforme o art. 15 (término do tratamento).
6. **Texto livre:** mascarar padrões de telefone, e-mail e CPF nas avaliações antes de
   qualquer análise, e não usar o texto para inferir dados sensíveis.
7. **Modelo:** documentar finalidade e variáveis, e não usar atributos que sirvam de
   proxy de dado sensível.

O dataset da prova é sintético, então nenhum desses riscos se concretiza aqui. Eles
existiriam com dados reais da MercadoFacil.

## HDFS: quantos blocos o `events.jsonl` em escala ocuparia

Dados: `events.jsonl` = **653.947.457 bytes** (medido com `ls -l`), bloco de
**128 MB = 134.217.728 bytes**, fator de replicação **3**.

```
blocos     = ⌈653.947.457 / 134.217.728⌉ = ⌈4,87⌉ = 5 blocos
             4 blocos cheios de 134.217.728 bytes
             1 bloco final de 653.947.457 − 4 × 134.217.728 = 117.076.545 bytes (111,7 MB)

réplicas   = 5 blocos × 3 = 15 réplicas de bloco no cluster

espaço bruto = 653.947.457 × 3 = 1.961.842.371 bytes ≈ 1,96 GB (1,83 GiB)
```

O espaço bruto é o tamanho do arquivo vezes 3, e não `15 × 128 MB = 1,92 GiB`: no HDFS, o
último bloco ocupa só o tamanho real dos dados, não o bloco inteiro.

**O que cada parâmetro garante:**

- **Bloco de 128 MB:** define a unidade de paralelismo e de leitura. Cada bloco vira, em
  geral, uma tarefa de map. Aqui seriam 5 tarefas paralelas. Blocos grandes reduzem a
  quantidade de metadados no NameNode (5 entradas, e não milhares) e fazem a leitura
  sequencial dominar o tempo de busca no disco. Com um bloco menor (por exemplo, 16 MB),
  seriam 39 blocos, com mais paralelismo e mais carga no NameNode.
- **Replicação 3:** tolerância a falhas e localidade. O arquivo sobrevive à perda de até
  2 DataNodes que tenham o mesmo bloco. A política padrão põe uma réplica num rack e duas
  em outro, então ele também sobrevive à perda de um rack inteiro. Com 3 cópias, o
  agendador tem mais chances de rodar a tarefa no nó que já tem o bloco, sem tráfego de
  rede. O custo é **triplicar o armazenamento** (654 MB viram 1,96 GB).
