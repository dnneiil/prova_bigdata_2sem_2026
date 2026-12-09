-- Consultas no Athena sobre o banco mercadofacil_gold (após o crawler).

-- 1. Receita por categoria (mesma regra do estágio sql), em escala.
SELECT category, revenue
FROM receita_por_categoria
ORDER BY revenue DESC;

-- 2. Funil por categoria.
SELECT category, views, add_to_cart, purchases,
       pct_carrinho_sobre_views, pct_compra_sobre_carrinho
FROM funil_por_categoria
ORDER BY pct_compra_sobre_carrinho;

-- 3. Organização física: a MESMA tabela de eventos em duas organizações.
--    (a) raw em JSON Lines, sem partição;
--    (b) silver em Parquet particionado por ano_mes.
--    Rode as duas consultas e anote "Data scanned" e "Run time" em nuvem.md.
CREATE EXTERNAL TABLE IF NOT EXISTS mercadofacil_gold.eventos_raw_json (
  event_id string, user_id bigint, product_id bigint,
  event_type string, price double, ts bigint
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://<bucket>/raw/events/'
TBLPROPERTIES ('ignore.malformed.json' = 'true');

CREATE EXTERNAL TABLE IF NOT EXISTS mercadofacil_gold.eventos_silver_parquet (
  event_id string, user_id bigint, product_id bigint,
  event_type string, price decimal(18,2), ts bigint, event_date date
)
PARTITIONED BY (ano_mes string)
STORED AS PARQUET
LOCATION 's3://<bucket>/silver/events/';

MSCK REPAIR TABLE mercadofacil_gold.eventos_silver_parquet;

-- Mesma pergunta nas duas: receita de compras em janeiro de 2024.
SELECT SUM(price) FROM mercadofacil_gold.eventos_raw_json
WHERE event_type = 'purchase'
  AND ts >= 1704067200 AND ts < 1706745600;

SELECT SUM(price) FROM mercadofacil_gold.eventos_silver_parquet
WHERE event_type = 'purchase'
  AND ano_mes = '2024-01';
