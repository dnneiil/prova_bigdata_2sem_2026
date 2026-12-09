# Nuvem: execução no AWS Academy Learner Lab

Região `us-east-1`, credenciais temporárias do Lab e a `LabRole` já existente.
Nenhuma role ou policy IAM é criada.

| Item | Onde |
|---|---|
| Infraestrutura | [`infra/`](infra/) (Terraform, provider `aws` 5.31.0) |
| Job de ETL | [`job/etl_mercadofacil.py`](job/etl_mercadofacil.py) |
| Regras da silver | [`REGRAS_SILVER.md`](REGRAS_SILVER.md) |
| Scripts | [`scripts/executar_nuvem.sh`](scripts/executar_nuvem.sh), [`scripts/rodar_local.sh`](scripts/rodar_local.sh), [`scripts/consultas_athena.sql`](scripts/consultas_athena.sql) |
| Evidências | [`evidencias/`](evidencias/) |

## Restrições do Learner Lab e o que foi contornado

| Restrição | Contorno |
|---|---|
| SCP bloqueia o recurso nativo `aws_s3_bucket` | O bucket é criado e removido pela AWS CLI dentro de um `terraform_data` (recurso nativo do Terraform ≥ 1.4, sem provider extra). O provisioner de criação executa `create-bucket`, bloqueia o acesso público (`put-public-access-block`) e liga a criptografia SSE-S3. O provisioner `when = destroy` executa `aws s3 rb --force`, que esvazia e remove o bucket no `terraform destroy`. O nome fica em `input`, porque um provisioner de destroy só pode ler `self`. |
| Não é permitido criar roles ou policies IAM | Job e crawler usam a `LabRole` por ARN (`var.lab_role_arn`). |
| Credenciais expiram a cada sessão | Ficam só no ambiente do terminal (`aws configure` ou variáveis), nunca no repositório. `terraform.tfvars` e o estado são ignorados pelo `.gitignore`. |
| Sessão de cerca de 4 horas | O job é validado antes no container (`scripts/rodar_local.sh`), e a primeira execução na nuvem usa volume pequeno. `terraform destroy` ao fim de cada sessão. |

**Por que `terraform_data` + CLI, e não outra alternativa:** o recurso
`aws_s3_directory_bucket` cria um bucket de outro tipo (S3 Express One Zone), que
o Glue 4.0 e o Athena não leem como um bucket comum. Uma stack do CloudFormation
criada pelo Terraform também resolveria, mas passaria por outro serviço que pode
estar bloqueado e esconderia o bucket dentro da stack. Com a CLI, o bucket entra no
ciclo `apply`/`destroy` e usa as mesmas credenciais que o Terraform. A limitação é que
o Terraform não detecta mudanças feitas no bucket fora dele (*drift*).

## 1. Reprodução

Comandos em ordem, a partir da raiz do repositório, numa máquina com Docker,
Terraform ≥ 1.4 e AWS CLI v2.

```bash
# 0. Credenciais do Lab: AWS Details -> Show -> copiar para ~/.aws/credentials
aws sts get-caller-identity                     # evidência 1

# 1. Gerar os dados (primeiro pequeno, depois o volume completo)
python gerar_dados.py --modo escala --seed 42 --saida aws-lab/data/escala --volume 100000
# python gerar_dados.py --modo escala --seed 42 --saida aws-lab/data/escala   # 5 milhões

# 2. Validar o job localmente, no container, sem AWS
docker build -t mercadofacil .
docker run --rm --network none -v "$PWD":/app -w /app mercadofacil \
  aws-lab/scripts/rodar_local.sh aws-lab/data/escala /tmp/lake

# 3. Infraestrutura
cp aws-lab/infra/terraform.tfvars.example aws-lab/infra/terraform.tfvars
#    editar: ARN da LabRole (IAM -> Roles -> LabRole) e nome do bucket
aws-lab/scripts/executar_nuvem.sh apply         # evidência 2 (init, fmt, validate, apply)

# 4. Ingestão na raw, ETL, catálogo e consulta
aws-lab/scripts/executar_nuvem.sh upload        # evidência 3 (s3 ls --summarize)
aws-lab/scripts/executar_nuvem.sh job           # evidência 4 (SUCCEEDED)
aws-lab/scripts/executar_nuvem.sh crawler
aws-lab/scripts/executar_nuvem.sh athena        # evidência 5
#    comparação de organização física: scripts/consultas_athena.sql, item 3

# 5. Remover tudo (ao fim de CADA sessão)
aws-lab/scripts/executar_nuvem.sh destroy       # evidência 6
```

Cada passo imprime a data e a hora em UTC, que aparecem nos prints. Também dá para
rodar `terraform plan` sozinho: `terraform -chdir=aws-lab/infra plan`.

## 2. Custo e dimensionamento

### Medição que serve de base

O mesmo `etl_mercadofacil.py` rodou no container (`scripts/rodar_local.sh`), sem
AWS, em 09/12/2026:

| Entrada | Saída | Tempo | Máquina |
|---|---|---:|---|
| `events.jsonl` 654 MB (5 milhões) + `products.json` 35 MB (250 mil) = 689 MB | silver: eventos 108 MB em 115 partições mensais e produtos 3,3 MB; quarentena: 0; gold: 2 tabelas de 5 linhas | **131 s** | Spark local, 12 núcleos, 4 GB no driver |

Vazão medida: 689 MB / 131 s / 12 núcleos = **0,44 MB/s por núcleo** (inclui a
partida do Spark, então é uma estimativa conservadora).

### Workers do job no Lab: `G.1X` × 2

- `G.1X` = 1 DPU = 4 vCPU e 16 GB. Com 2 workers (o mínimo), há 8 vCPU. Pela vazão
  medida, os 689 MB levariam cerca de 3,3 minutos de processamento, mais a partida do
  Glue.
- 16 GB por worker cobrem com folga o shuffle da deduplicação (5 milhões de linhas,
  108 MB em Parquet).
- Mais workers reduziriam pouco o tempo total, porque a partida do Glue não diminui.
  Como o custo é por DPU-hora, dobrar os workers não traz vantagem para um job de
  poucos minutos.
- **O tempo real no Glue (`ExecutionTime` e `DPUSeconds`) é impresso por
  `executar_nuvem.sh job` e deve substituir esta estimativa depois da execução no Lab.**

### Preços unitários (us-east-1)

| Item | Preço | Fonte | Consulta |
|---|---|---|---|
| Glue ETL job (Spark) | US$ 0,44 por DPU-hora, cobrado por segundo, mínimo de 1 min | <https://aws.amazon.com/glue/pricing/> | 09/12/2026 |
| Glue job Flex | US$ 0,29 por DPU-hora | <https://aws.amazon.com/glue/pricing/> | 09/12/2026 |
| Glue crawler | US$ 0,44 por DPU-hora | <https://aws.amazon.com/glue/pricing/> | 09/12/2026 |
| Glue Data Catalog | 1 milhão de objetos e 1 milhão de requisições grátis por mês | <https://aws.amazon.com/glue/pricing/> | 09/12/2026 |
| Athena | US$ 5,00 por TB escaneado, mínimo de 10 MB por consulta | <https://aws.amazon.com/athena/pricing/> | 09/12/2026 |
| S3 Standard | US$ 0,023 por GB-mês (primeiros 50 TB) | <https://aws.amazon.com/s3/pricing/> | 09/12/2026 |
| S3 requisições | US$ 0,005 por 1.000 PUT; US$ 0,0004 por 1.000 GET | <https://aws.amazon.com/s3/pricing/> | 09/12/2026 |

> Os valores foram obtidos por busca nas páginas oficiais em 09/12/2026. Os preços de
> S3 vieram de textos da própria AWS, não da tabela da página de preços. **Confira a
> página antes da entrega** e ajuste a conta se algo mudou.

### Premissas do cenário de 1 TB por base

| Premissa | Valor | Justificativa |
|---|---|---|
| Bases | eventos, produtos, avaliações e features com 1 TB cada na raw (JSON/Parquet como gerados) | Enunciado |
| O que o job lê | eventos (1 TB) e produtos (1 TB) = 2 TB por execução | É o que o job usa; avaliações e features só ficam guardadas na raw |
| Frequência | 1 execução por dia, reprocessando tudo (pior caso) | Hoje o job não é incremental |
| Tempo | vazão medida de 0,44 MB/s por vCPU, extrapolada linearmente | Seção acima; ignora o ganho de ler o S3 em paralelo e a perda do shuffle maior |
| Silver | 16,6% do JSON nos eventos e 9,5% nos produtos (razões medidas) = 166 GB + 95 GB = 261 GB | Medição da silver local |
| Retenção | raw e silver mantidas o mês inteiro; gold desprezível (KB) | |
| Crawler | 2 DPU por 10 minutos por execução (premissa conservadora; a gold tem 2 tabelas pequenas) | |
| Consultas | 1.000 por mês na gold (mínimo de 10 MB cada) e 100 por mês na silver, filtrando 1 mês (1/115 da tabela = 1,44 GB, sem contar a poda de colunas) | Uso típico de um painel e de análises pontuais |

### Conta mensal

```
Glue job      2.000.000 MB ÷ 0,44 MB/s/vCPU = 1.267 vCPU-h = 316,8 DPU-h por execução
              316,8 DPU-h × US$ 0,44            = US$ 139,39 por execução
              × 30 execuções                    = US$ 4.181,64
              (com 100 workers G.1X: cerca de 3,2 h por execução)
Crawler       2 DPU × 1/6 h × US$ 0,44 × 30     = US$ 4,40
S3 raw        4 TB = 4.096 GB × US$ 0,023       = US$ 94,21
S3 silver     261 GB × US$ 0,023                = US$ 6,00
S3 requisições  GET: 2 TB ÷ 128 MB ≈ 15.625 por execução × 30 = 468.750 → US$ 0,19
                PUT: 261 GB ÷ 128 MB ≈ 2.040 por execução × 30 = 61.200 → US$ 0,31
Athena gold   1.000 × 10 MB = 10 GB  × US$ 5/TB = US$ 0,05
Athena silver 100 × 1,44 GB = 144 GB × US$ 5/TB = US$ 0,72
Data Catalog  < 1 milhão de objetos e requisições = US$ 0,00
-------------------------------------------------------------------
Total                                            ≈ US$ 4.287 por mês
```

### O que domina o custo e o que eu mudaria

- **O Glue é 97,5% do total** (US$ 4.182 de US$ 4.287), porque reprocessa 2 TB por
  dia. O armazenamento é 2,3%, e o Athena é quase nada, graças à gold agregada e à
  silver particionada.
- **Processamento incremental:** ler só os dados novos do dia. Se 1 TB de eventos se
  acumula em um ano, entram cerca de 5,5 GB por dia (eventos e produtos), ou 0,87
  DPU-h, o que dá **US$ 0,38 por dia e US$ 11,40 por mês** no Glue. É a mudança de
  maior efeito.
- **Glue Flex** para o job diário, que não tem urgência: de US$ 0,44 para US$ 0,29 por
  DPU-hora (−34%).
- **Converter a raw para Parquet na ingestão:** o job leria 1/6 dos bytes (razão
  medida de 16,6%), com redução proporcional do tempo.
- **Ciclo de vida no S3:** mover a raw com mais de 30 dias para S3 Standard-IA ou
  Glacier, já que ela só é lida em reprocessamentos.
- **Nunca consultar a raw em JSON no Athena:** uma consulta que varre 1 TB de eventos
  custa US$ 5,00. A mesma consulta sobre um mês da silver custa menos de US$ 0,01.

## 3. Organização física dos dados

**Tabela comparada:** eventos, nas duas organizações abaixo, com a mesma pergunta:
receita de compras em janeiro de 2024 (`scripts/consultas_athena.sql`, item 3).

| | (a) `eventos_raw_json` | (b) `eventos_silver_parquet` |
|---|---|---|
| Formato | JSON Lines (texto) | Parquet com Snappy (colunar) |
| Partição | nenhuma | `ano_mes` (115 partições) |
| Tamanho total (medido localmente) | 654 MB | 108 MB |
| Bytes da partição consultada | não se aplica: lê o arquivo inteiro | `ano_mes=2024-01`: 0,96 MB (1 arquivo) |
| **Dados escaneados no Athena** | *preencher após a execução no Lab* | *preencher após a execução no Lab* |
| **Tempo de execução no Athena** | *preencher após a execução no Lab* | *preencher após a execução no Lab* |

**Expectativa, pelos tamanhos medidos:** (a) escaneia cerca de 654 MB; (b) escaneia no
máximo 0,96 MB, cerca de 680 vezes menos, e ainda menos com a leitura só das colunas
`event_type` e `price`.

**Por que a diferença ocorre:**

1. **Poda de partição:** o filtro `ano_mes = '2024-01'` faz o Athena listar só a pasta
   desse mês. As outras 114 partições nem são abertas. No JSON sem partição, o filtro
   por `ts` só é aplicado depois de ler e interpretar cada linha.
2. **Formato colunar:** o Parquet guarda cada coluna separada. A consulta lê só
   `event_type`, `price` e a partição, e ignora `event_id`, `user_id`, `product_id` e
   `ts`. O JSON obriga a ler a linha inteira.
3. **Compressão e tipos binários:** números em binário com Snappy ocupam muito menos
   que o texto `"price": 277.29`. O próprio arquivo é 6 vezes menor.
4. **Estatísticas por bloco:** o Parquet guarda mínimo e máximo por grupo de linhas,
   o que permite pular blocos inteiros mesmo dentro de uma partição.

Como o Athena cobra por byte escaneado, a diferença no volume é também a diferença no
custo.

## 4. IAM de menor privilégio

A `LabRole` do Learner Lab tem permissões amplas. Em produção, o job e o crawler
usariam uma role própria (sem nada disso criado no Lab), com confiança só em
`glue.amazonaws.com` e com as permissões abaixo, restritas ao bucket
`<bucket>` e ao banco `mercadofacil_gold`.

| Quem | Ação | Recurso | Por quê |
|---|---|---|---|
| Job | `s3:GetObject` | `arn:aws:s3:::<bucket>/raw/*`, `arn:aws:s3:::<bucket>/scripts/*` | Ler o dataset e o próprio script |
| Job | `s3:ListBucket` com condição `s3:prefix` em `raw/*`, `silver/*`, `quarentena/*`, `gold/*` | `arn:aws:s3:::<bucket>` | O Spark lista os prefixos antes de ler e de sobrescrever |
| Job | `s3:PutObject`, `s3:DeleteObject`, `s3:GetObject` | `arn:aws:s3:::<bucket>/silver/*`, `.../quarentena/*`, `.../gold/*` | Escrever as camadas (o `overwrite` apaga a versão anterior) |
| Job | **nenhuma** escrita em `raw/*` | | A raw é imutável: protege o original para reprocessar |
| Job e crawler | `logs:CreateLogGroup`, `logs:CreateLogStream`, `logs:PutLogEvents` | `arn:aws:logs:us-east-1:<conta>:log-group:/aws-glue/*` | Logs do job e do crawler |
| Job | `cloudwatch:PutMetricData` com condição `cloudwatch:namespace = Glue` | `*` | Métricas do job (`--enable-metrics`); essa ação não aceita ARN de recurso |
| Crawler | `s3:GetObject`, `s3:ListBucket` | `.../gold/*` e o bucket com prefixo `gold/` | Inferir o esquema da gold |
| Crawler | `glue:GetDatabase`, `glue:GetTable(s)`, `glue:CreateTable`, `glue:UpdateTable`, `glue:BatchGetPartition`, `glue:BatchCreatePartition` | `catalog`, `database/mercadofacil_gold`, `table/mercadofacil_gold/*` | Registrar as tabelas |
| Analista (Athena) | `athena:StartQueryExecution`, `GetQueryExecution`, `GetQueryResults`; `glue:GetTable(s)`, `GetDatabase`, `GetPartitions`; `s3:GetObject` em `gold/*`; `s3:PutObject`/`GetObject` em `athena-resultados/*` | Workgroup e recursos acima | Só consulta a gold, sem acesso à raw nem à silver |

Exemplo da parte de S3 do job, em JSON de policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "LerRaw", "Effect": "Allow", "Action": "s3:GetObject",
     "Resource": ["arn:aws:s3:::<bucket>/raw/*", "arn:aws:s3:::<bucket>/scripts/*"]},
    {"Sid": "EscreverCamadas", "Effect": "Allow",
     "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
     "Resource": ["arn:aws:s3:::<bucket>/silver/*", "arn:aws:s3:::<bucket>/quarentena/*",
                  "arn:aws:s3:::<bucket>/gold/*"]},
    {"Sid": "Listar", "Effect": "Allow", "Action": "s3:ListBucket",
     "Resource": "arn:aws:s3:::<bucket>",
     "Condition": {"StringLike": {"s3:prefix": ["raw/*", "scripts/*", "silver/*", "quarentena/*", "gold/*"]}}}
  ]
}
```

## Situação da execução no Learner Lab

| Item | Situação |
|---|---|
| `terraform fmt -check` e `terraform validate` | Executados em 09/12/2026, sem erros |
| `terraform plan` | Exige credenciais do Lab: a executar pelo estudante |
| Job local sobre volume menor (amostra) e sobre 5 milhões de eventos | Executado: `tests/test_etl.py` (3 testes) e ETL completo em 131 s |
| Evidências 1 a 6 | **Pendentes:** dependem de uma sessão no Learner Lab |
