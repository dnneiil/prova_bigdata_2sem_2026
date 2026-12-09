# Decisões técnicas

Cada entrada traz: problema, escolha, alternativas consideradas, por que a escolha,
limitações e riscos, e o que mudaria em outro cenário. Os números vêm das execuções
registradas em `analise.md` e `aws-lab/nuvem.md`.

## Ambiente de execução
- **Problema:** executar os 11 estágios com Python 3.10, JDK 17 e versões fixas, em um container sem rede.
- **Escolha:** imagem `python:3.10-slim-bookworm` com `openjdk-17-jdk-headless`, `procps` (comando `ps`, usado pelos scripts do Spark), `libnss-myhostname` (resolve o nome do container sem rede) e as bibliotecas do `requirements.txt`. O `run.sh` chama uma CLI que importa somente o estágio pedido.
- **Alternativas consideradas:** `python:3.10-slim`, sem fixar o Debian, e uma imagem pronta do Apache Spark.
- **Por que a escolha:** a tag sem Debian fixo pode passar a apontar para uma versão sem o pacote do JDK 17. Uma imagem pronta do Spark traria uma segunda instalação, pois o `pyspark==3.5.1` já inclui o Spark. Nos testes com `--network none`, o Java não resolvia o nome da máquina, e com `--user 1000` o Spark não iniciava. O `libnss-myhostname` e a criação do usuário 1000 resolveram os dois casos, e os 13 testes passaram como root, como usuário 1000 e com o repositório somente leitura.
- **Limitações e riscos:** a imagem tem cerca de 2 GB. O `apt` instala a correção mais recente do JDK 17, não uma versão exata. Usuários diferentes de root e 1000 não conseguem iniciar o Spark. A sessão local usa 2 núcleos e 2 partições de shuffle, valores pensados para a amostra de 60 eventos.
- **O que mudaria em outro cenário:** com volume de produção, o Spark rodaria em um cluster, e os valores de núcleos e partições viriam da configuração dele.

## wordcount
- **Problema:** contar as palavras dos títulos do catálogo: 10 títulos na amostra e 250 mil na escala padrão.
- **Escolha:** MapReduce em Python, com split por faixa de bytes, map, combine, partição por CRC32, shuffle, reduce e ordenação final. São 2 mappers e 2 reducers em processos separados, sem memória compartilhada.
- **Alternativas consideradas:** Hadoop Streaming, que executaria o mesmo map e reduce em um cluster com HDFS e tolerância a falhas, e um `Counter` do Python, que contaria tudo em um só processo.
- **Por que a escolha:** o vocabulário dos títulos é fechado (5 adjetivos, 8 substantivos e 5 marcas, no máximo 18 palavras). Com o combine, cada mapper envia até 18 pares ao shuffle, em vez dos 375 mil que emitiria com 250 mil títulos de 3 palavras. Em um teste com 250 mil linhas (a amostra repetida), o estágio levou 1,0 s, incluindo a criação dos processos. Instalar o Hadoop aumentaria a imagem sem ganho nesse volume.
- **Limitações e riscos:** no mesmo teste, o `Counter` levou 0,2 s. O paralelismo aqui demonstra o paradigma, não acelera. O shuffle passa pela memória do processo principal, tudo roda em uma máquina e não há reexecução de tarefas que falham.
- **O que mudaria em outro cenário:** com textos livres, de vocabulário muito maior, ou arquivos maiores que a memória, eu usaria Spark ou Hadoop, que fazem o shuffle em disco e entre máquinas.

## stream
- **Problema:** contar eventos por `event_type` consumindo `events.jsonl` como fluxo: 60 eventos na amostra e 5 milhões na escala, com só 3 tipos possíveis.
- **Escolha:** Spark Structured Streaming. Um "produtor" fatia o arquivo em 4 lotes numa pasta de chegada. A fonte de arquivos lê 1 lote por microlote (`maxFilesPerTrigger=1`), o `groupBy("event_type").count()` guarda a contagem no estado do Spark e o modo `complete` entrega o acumulado a cada microlote (`foreachBatch`). O gatilho `availableNow` consome tudo e encerra.
- **Alternativas consideradas:** Kafka com um consumidor Python ou com o conector Kafka do Spark. Também uma leitura linha a linha com contador em Python.
- **Por que a escolha:** o container roda sem rede, e o Kafka exigiria um broker e um ZooKeeper/KRaft dentro dele, além do jar do conector, que não vem no `pyspark`. A fonte de arquivos é a forma nativa de streaming do Spark sem serviço externo e mantém o estado entre microlotes, que é o ponto do requisito. O teste confere 4 microlotes e o mesmo resultado de uma contagem em lote. Com só 3 chaves, o estado é mínimo.
- **Limitações e riscos:** a "fonte" é simulada pela divisão do arquivo. Não há reprocessamento por offset nem garantia de ordem entre produtores. Cada execução cria um checkpoint temporário, então não há retomada após falha. Na amostra, a inicialização do Spark domina o tempo do estágio.
- **O que mudaria em outro cenário:** com eventos chegando de verdade de vários serviços, eu usaria Kafka (ou Kinesis na AWS) como fonte, com checkpoint persistente para retomar do último offset.

## NoSQL
- **Problema:** contar produtos por categoria no catálogo (10 produtos na amostra, 250 mil na escala), que tem um registro por produto e é lido sempre inteiro.
- **Escolha:** modelo de documentos. Cada produto é um documento autocontido numa coleção em memória (`Colecao`), e a contagem é um pipeline de agregação no estilo do MongoDB: `$group` por `$category` com `$sum: 1`, seguido de `$sort`. O parser normaliza tipos e a ordem dos campos, e o printer serializa de volta para o array JSON. Um teste com Hypothesis prova `parse(print(parse(x))) == parse(x)`.
- **Alternativas consideradas:** chave-valor (chave `product_id`, valor serializado) e o próprio MongoDB em um container.
- **Por que a escolha:** o arquivo de entrada já é um array de documentos JSON com os mesmos 5 campos, então não há mapeamento a fazer. No modelo chave-valor, agrupar por categoria exigiria ler e desserializar todos os valores ou manter um índice secundário à mão. O MongoDB exigiria um serviço a mais no container sem rede para contar 10 documentos.
- **Limitações e riscos:** a coleção fica em memória e não persiste. O `$group` aceita só o acumulador `$sum: 1`. Não há índices: cada consulta percorre a coleção inteira.
- **O que mudaria em outro cenário:** com o catálogo mudando com frequência e sendo consultado por vários serviços, eu usaria um MongoDB (ou DocumentDB na AWS) com índice em `category`.

## RDD
- **Problema:** somar a receita de compras por usuário: 6 compras na amostra e cerca de 500 mil na escala (10% dos eventos são compras).
- **Escolha:** API de RDD do Spark: `textFile` → `map(json.loads)` → `filter(purchase)` → `map((user_id, Decimal(price)))` → `reduceByKey(soma)` → `sortByKey` → `collect`. O preço vira `Decimal` a partir do texto, então a soma dos centavos é exata.
- **Alternativas consideradas:** `groupByKey` seguido de soma, e a API de DataFrame (fora do requisito).
- **Por que a escolha:** o `reduceByKey` combina as compras de cada usuário dentro da partição antes do shuffle, enviando um valor por usuário e partição. O `groupByKey` enviaria todas as compras pela rede. O `Decimal` evita erro de arredondamento de `float` acumulado ao longo de milhares de compras por usuário.
- **Limitações e riscos:** `json.loads` em Python, linha a linha, é mais lento que o leitor JSON nativo do DataFrame. O `Decimal` é mais lento que `float`. O `collect` traz o resultado para o driver, o que só é viável porque a saída é um arquivo único com no máximo uma linha por usuário.
- **O que mudaria em outro cenário:** com muitos milhões de usuários, eu gravaria a saída de forma distribuída e só depois juntaria os arquivos.

## SQL
- **Problema:** somar a receita por categoria, juntando eventos (5 milhões na escala) com o catálogo (250 mil).
- **Escolha:** Spark SQL sobre os Parquet registrados como views temporárias, com `JOIN` por `product_id`, `WHERE event_type = 'purchase'` e `SUM(CAST(price AS DECIMAL(38,2)))` por categoria.
- **Alternativas consideradas:** a mesma agregação pela API de DataFrame (`groupBy().agg()`), ou pandas.
- **Por que a escolha:** o enunciado pede a agregação em SQL. O Parquet já tem esquema e é colunar, então o Spark lê só `product_id`, `event_type`, `price` e `category`. O catálogo é bem menor que os eventos, e o otimizador pode escolher broadcast join. O cast para `DECIMAL` deixa a soma exata e igual à do job da nuvem.
- **Limitações e riscos:** compras de produtos ausentes do catálogo somem no `JOIN` interno, sem aviso. Isso é tratado na silver da nuvem, não aqui.
- **O que mudaria em outro cenário:** se a consulta fosse diária sobre o histórico, eu leria a gold já agregada, sem refazer o `JOIN`.

## ML
- **Problema:** prever `converteu` com `price`, `price_ratio` e `user_bucket`, na configuração fixa do enunciado.
- **Escolha:** `DecisionTreeClassifier(random_state=42)` do scikit-learn, com `train_test_split(test_size=0.3, random_state=42, shuffle=True)`, lendo o Parquet com pandas. `event_type_idx` fica fora porque revela o rótulo (ver `analise.md`).
- **Alternativas consideradas:** Spark MLlib, que distribuiria o treino.
- **Por que a escolha:** o contrato fixa o scikit-learn e a divisão. Só o mesmo algoritmo e a mesma semente garantem o mesmo resultado. Com 60 linhas na amostra, subir o Spark custaria mais que o treino. O teste confere que duas execuções geram arquivos idênticos.
- **Limitações e riscos:** o conjunto de teste da amostra tem só 18 linhas, então cada acerto muda a acurácia em 5,6 pontos. Com 90% de não compras, a acurácia sozinha engana. Por isso a comparação com a classe majoritária fica em `analise.md`.
- **O que mudaria em outro cenário:** em produção, eu usaria AUC ou F1 da classe positiva e validação cruzada estratificada.

## NLP
- **Problema:** classificar o sentimento de avaliações curtas (15 na amostra, com 4 a 6 palavras sem acento).
- **Escolha:** léxico em `frozenset`, tokenização por `str.split()` e comparação positivos × negativos, com empate em `neu`. Só biblioteca padrão.
- **Alternativas consideradas:** NLTK ou spaCy com léxico de sentimento em português, ou um classificador treinado com o `rating` como rótulo.
- **Por que a escolha:** as regras e os léxicos estão fixados no contrato, e qualquer normalização extra (minúsculas, acentos) mudaria o resultado esperado. O `frozenset` dá busca O(1) por token, e uma passada por avaliação é linear no texto.
- **Limitações e riscos:** "nao gostei" conta 1 positivo e 1 negativo e dá `neu`. Não há negação, intensidade nem variações ("ótima" com acento não casa com "otima").
- **O que mudaria em outro cenário:** com textos reais e longos, eu treinaria um classificador usando o `rating` como rótulo.

## DW
- **Problema:** ranquear as 5 categorias de maior receita a partir do CSV do estágio `sql` (3 categorias na amostra, 5 no domínio).
- **Escolha:** Python puro: `csv.DictReader`, receita como `Decimal` e ordenação por `(-receita, categoria)`.
- **Alternativas consideradas:** `RANK()`/`ROW_NUMBER()` em Spark SQL ou em SQLite.
- **Por que a escolha:** a entrada tem no máximo 5 linhas (o domínio de categorias é fixo), então o Spark só adicionaria tempo de inicialização. O `Decimal` evita que `10.10` e `10.1` empatem errado. O desempate por categoria é o mesmo de um `ROW_NUMBER() OVER (ORDER BY revenue DESC, category)`.
- **Limitações e riscos:** empates recebem posições diferentes (comportamento de `ROW_NUMBER`, não de `RANK`), como pede o contrato.
- **O que mudaria em outro cenário:** com milhares de categorias, a consulta iria para o Athena sobre a gold, com função de janela.

## visualização
- **Problema:** calcular a participação de cada categoria do top 5 na receita, para o painel.
- **Escolha:** Python puro, com `pct_share = revenue / total × 100` em `float` e formatação `f"{x:.2f}"`, exatamente como a fórmula do enunciado. Os gráficos de `docs/visualizacao.md` são gerados por `scripts/gerar_graficos.py` (matplotlib, fora do container da correção).
- **Alternativas consideradas:** calcular com `Decimal` e arredondamento `ROUND_HALF_UP`.
- **Por que a escolha:** o contrato define a fórmula. `Decimal` com outro modo de arredondamento poderia divergir na segunda casa em valores terminados em 5. As participações somam 100,01 ou 99,99 em alguns casos, e isso é registrado como limitação, não corrigido.
- **Limitações e riscos:** o total é o do top 5, não o da empresa. Com mais de 5 categorias, `pct_share` superestima a participação real.
- **O que mudaria em outro cenário:** com mais de 5 categorias, eu calcularia a participação sobre o total geral e acrescentaria a linha "outras".

## pipeline integrado
- **Problema:** executar os estágios em sequência sobre o diretório bruto e resumir os resultados num JSON.
- **Escolha:** o pipeline chama a função `executar` de cada estágio no mesmo processo, gravando as saídas intermediárias numa pasta temporária, e monta o resumo lendo esses arquivos. A sessão Spark é criada uma vez e reaproveitada por `stream`, `rdd` e `sql`.
- **Alternativas consideradas:** chamar `./run.sh` como subprocesso para cada estágio, ou usar um orquestrador (Airflow).
- **Por que a escolha:** o resumo é montado a partir dos mesmos arquivos que cada estágio grava sozinho, então o teste confere a coerência campo a campo. Um subprocesso por estágio iniciaria a JVM 3 vezes, em vez de uma. O Airflow é um serviço a mais para 8 passos lineares.
- **Limitações e riscos:** um estágio que falha interrompe o pipeline, sem retomada. O `wordcount` não entra porque o resumo não usa a saída dele.
- **O que mudaria em outro cenário:** com execuções agendadas e dependências entre equipes, eu usaria Step Functions ou Airflow, com reexecução por etapa.

## api
- **Problema:** servir 5 consultas sobre arquivos pequenos (no máximo algumas dezenas de linhas), no container sem rede, pronta em até 30 s e com clientes simultâneos.
- **Escolha:** `ThreadingHTTPServer` da biblioteca padrão. Cada conexão é atendida numa thread. Os 4 arquivos são lidos e validados na inicialização e mantidos em memória, somente leitura. Rotas fora da lista dão `404`, e métodos diferentes de `GET` dão `405` com `Allow: GET`. Todas as respostas são JSON com `sort_keys=True`.
- **Alternativas consideradas:** FastAPI com Uvicorn, ou Flask.
- **Por que a escolha:** nenhuma das duas está no `requirements.txt`, e o container é construído sem permitir versões fora dele. Como os dados são imutáveis depois da carga, as threads não precisam de trava. A API ficou pronta em 2 s no container, e o teste com 64 requisições em 16 threads devolveu respostas idênticas.
- **Limitações e riscos:** uma thread por conexão não escala para milhares de clientes, e não há HTTPS, autenticação nem limite de taxa. Novos resultados exigem reiniciar o serviço.
- **O que mudaria em outro cenário:** com uso externo, eu usaria FastAPI com Uvicorn atrás de um balanceador, e leitura direta do Athena ou de um cache.

## Nuvem (AWS)

### Alternativa ao recurso bloqueado para criar o bucket
- **Problema:** o `aws_s3_bucket` é bloqueado por uma SCP do Learner Lab, mas o bucket precisa ser criado e removido pelo Terraform.
- **Escolha:** `terraform_data` com provisioners `local-exec`: na criação, `aws s3api create-bucket`, bloqueio de acesso público e SSE-S3; no `destroy`, `aws s3 rb --force` (esvazia e remove).
- **Alternativas consideradas:** `aws_s3_directory_bucket` (S3 Express One Zone) e uma stack do CloudFormation criada pelo Terraform.
- **Por que a escolha:** o bucket de diretório é de outro tipo, com outra API, e não serve de origem comum para o Glue 4.0 e o Athena. O CloudFormation depende de outro serviço que também pode estar restrito no Lab. A CLI usa as mesmas credenciais do Terraform e põe o bucket no ciclo `apply`/`destroy`.
- **Limitações e riscos:** o Terraform não enxerga mudanças feitas no bucket fora dele (*drift*), e a máquina que executa precisa ter a AWS CLI.
- **O que mudaria em outro cenário:** numa conta sem a SCP, eu usaria `aws_s3_bucket` com `force_destroy = true` e os recursos de bloqueio público e criptografia do provider.

### Definição e propósito de cada camada (`raw`, `silver`, `gold`)
- **Problema:** separar o dado original, o dado confiável e o dado pronto para consulta.
- **Escolha:** `raw/` recebe os arquivos do gerador sem alteração, uma pasta por arquivo. `silver/` guarda Parquet tipado e validado, com eventos particionados por mês. `quarentena/` guarda os rejeitados com o motivo. `gold/` guarda agregados de negócio em Parquet, num arquivo cada.
- **Alternativas consideradas:** duas camadas (raw e uma única tabela final).
- **Por que a escolha:** a raw imutável permite reprocessar quando uma regra muda. A silver evita repetir validação e conversão de tipos em cada consulta (o JSONL tem 654 MB, contra 89 MB do mesmo dado em Parquet). A gold tem 5 linhas por tabela, e o Athena a consulta em segundos.
- **Limitações e riscos:** três cópias do dado custam armazenamento. A silver é reescrita inteira a cada execução (sem carga incremental).
- **O que mudaria em outro cenário:** com chegada diária, eu processaria só a partição do dia na silver (sobrescrita dinâmica de partição).

### Regras de validação da silver e tratamento dos rejeitados
- **Problema:** garantir tipos, domínio e unicidade sem perder registros em silêncio.
- **Escolha:** leitura de todos os campos como texto, validação por regra com um motivo por registro, deduplicação por `event_id` (mantendo o menor `ts`) e verificação de `lidos = silver + quarentena`, com falha do job se não bater. Regras em `aws-lab/REGRAS_SILVER.md`.
- **Alternativas consideradas:** ler com o esquema tipado e descartar o que vier nulo (`mode=DROPMALFORMED`).
- **Por que a escolha:** com o esquema tipado, `"abc"` em `user_id` vira nulo, e não dá para distinguir um nulo da origem de um erro de tipo. Com `DROPMALFORMED`, o registro some sem deixar rastro, o que viola o objetivo O4. O teste com 9 eventos defeituosos confere cada motivo.
- **Limitações e riscos:** a deduplicação usa uma janela por `event_id`, o que exige shuffle de todos os eventos. Datas no futuro não são rejeitadas, de propósito (o dataset vai até 2033).
- **O que mudaria em outro cenário:** com duplicatas raras e volume muito maior, eu deduplicaria só dentro da janela de chegada recente.

### Escolha das tabelas gold
- **Problema:** atender às perguntas do planejamento com tabelas pequenas, consultáveis no Athena.
- **Escolha:** `receita_por_categoria` (mesma regra do estágio `sql`, para comparar a escala com a amostra) e `funil_por_categoria` (views, carrinhos, compras e taxas de passagem).
- **Alternativas consideradas:** receita por usuário e receita diária.
- **Por que a escolha:** o funil responde à pergunta de Produto (onde se perdem clientes). Receita por usuário seria dado pessoal agregado na camada de consumo, o que contraria a minimização (`fundamentos.md`). Receita diária pode ser obtida da silver particionada.
- **Limitações e riscos:** as taxas do funil são agregadas, não por sessão: um carrinho pode não corresponder à visualização do mesmo usuário.
- **O que mudaria em outro cenário:** com identificador de sessão, eu calcularia o funil por sessão.

### Tipo e número de workers do job
- **Problema:** processar 654 MB de eventos com o menor custo e um tempo aceitável numa sessão do Lab.
- **Escolha:** `G.1X` (1 DPU: 4 vCPU e 16 GB) com 2 workers, o mínimo do Glue 4.0.
- **Alternativas consideradas:** `G.2X` ou 10 workers (o padrão do console).
- **Por que a escolha:** o dado comprimido cabe com folga na memória de 2 workers, e o job local, com o mesmo código, processou os 5 milhões de eventos numa máquina com 12 núcleos (tempo em `aws-lab/nuvem.md`). Mais workers reduzem pouco o tempo de um job curto, porque a partida do Glue tem duração fixa, e o custo é por DPU-hora.
- **Limitações e riscos:** o tempo real no Glue não foi medido pela IA (depende da execução no Lab). Com 1 TB, 2 workers seriam lentos demais (estimativa em `nuvem.md`).
- **O que mudaria em outro cenário:** para 1 TB, eu usaria auto scaling do Glue 4.0 com um máximo de workers dimensionado pela medição.

### Organização física dos dados comparada no Athena
- **Problema:** mostrar o efeito do formato e da partição no volume escaneado e no tempo.
- **Escolha:** comparar a mesma tabela de eventos em (a) JSON Lines sem partição, na raw, e (b) Parquet particionado por `ano_mes`, na silver, com a mesma pergunta (receita de compras em janeiro de 2024). Consultas em `aws-lab/scripts/consultas_athena.sql`.
- **Alternativas consideradas:** comparar Parquet com e sem partição.
- **Por que a escolha:** a comparação JSON × Parquet particionado mostra os dois efeitos de uma vez: colunar (lê só `event_type`, `price`) e poda de partição (lê só um mês). A partição por mês dá cerca de 115 partições. A primeira versão, por dia, gerava cerca de 3.500 pastas de arquivos pequenos e o ETL local passou de 10 minutos sem terminar.
- **Limitações e riscos:** os números do Athena dependem da execução no Lab. O Parquet não ajuda em consultas que precisam de todas as colunas de todos os meses.
- **O que mudaria em outro cenário:** com consultas sempre por categoria, eu ordenaria os arquivos por `product_id` ou particionaria por categoria.
