-- Modelo dimensional da MercadoFacil (esquema estrela).
-- Grão da fato: um evento de navegação (view, add_to_cart ou purchase).
-- SQL ANSI; testado no SQLite (tests/test_modelo_dimensional.py).

CREATE TABLE dim_data (
    sk_data        INTEGER PRIMARY KEY,      -- AAAAMMDD
    data           DATE        NOT NULL,
    ano            SMALLINT    NOT NULL,
    trimestre      SMALLINT    NOT NULL,
    mes            SMALLINT    NOT NULL,
    dia            SMALLINT    NOT NULL,
    dia_semana     SMALLINT    NOT NULL,     -- 1 = domingo
    fim_de_semana  BOOLEAN     NOT NULL
);

CREATE TABLE dim_usuario (
    sk_usuario     INTEGER PRIMARY KEY,
    user_id        BIGINT      NOT NULL UNIQUE,  -- chave natural
    user_bucket    SMALLINT                      -- segmento anônimo, sem dado pessoal
);

CREATE TABLE dim_produto (
    sk_produto     INTEGER PRIMARY KEY,
    product_id     BIGINT      NOT NULL,         -- chave natural
    titulo         VARCHAR(200),
    marca          VARCHAR(50),
    categoria      VARCHAR(50) NOT NULL,
    preco_lista    DECIMAL(18,2) NOT NULL,
    valido_de      DATE        NOT NULL,         -- SCD tipo 2: histórico de preço e categoria
    valido_ate     DATE,
    atual          BOOLEAN     NOT NULL
);

CREATE TABLE dim_tipo_evento (
    sk_tipo_evento SMALLINT    PRIMARY KEY,
    tipo_evento    VARCHAR(20) NOT NULL UNIQUE,  -- view, add_to_cart, purchase
    etapa_funil    SMALLINT    NOT NULL          -- 1, 2, 3
);

CREATE TABLE fato_evento (
    event_id       VARCHAR(20) PRIMARY KEY,      -- dimensão degenerada
    sk_data        INTEGER     NOT NULL REFERENCES dim_data (sk_data),
    sk_usuario     INTEGER     NOT NULL REFERENCES dim_usuario (sk_usuario),
    sk_produto     INTEGER     NOT NULL REFERENCES dim_produto (sk_produto),
    sk_tipo_evento SMALLINT    NOT NULL REFERENCES dim_tipo_evento (sk_tipo_evento),
    ts_evento      BIGINT      NOT NULL,         -- epoch em segundos
    preco          DECIMAL(18,2) NOT NULL,       -- preço praticado no evento
    valor_receita  DECIMAL(18,2) NOT NULL,       -- = preco se purchase, senão 0 (aditiva)
    qtd_evento     SMALLINT    NOT NULL DEFAULT 1
);

-- Pergunta de negócio: em cada categoria, que fração das adições ao carrinho vira
-- compra, e qual a receita por mês? Mostra onde o funil perde clientes depois do
-- carrinho (decisão: atuar no checkout da categoria com a menor taxa).
SELECT
    p.categoria,
    d.ano,
    d.mes,
    SUM(CASE WHEN t.tipo_evento = 'view'        THEN f.qtd_evento ELSE 0 END) AS visualizacoes,
    SUM(CASE WHEN t.tipo_evento = 'add_to_cart' THEN f.qtd_evento ELSE 0 END) AS carrinhos,
    SUM(CASE WHEN t.tipo_evento = 'purchase'    THEN f.qtd_evento ELSE 0 END) AS compras,
    ROUND(100.0 * SUM(CASE WHEN t.tipo_evento = 'purchase' THEN f.qtd_evento ELSE 0 END)
          / NULLIF(SUM(CASE WHEN t.tipo_evento = 'add_to_cart' THEN f.qtd_evento ELSE 0 END), 0), 2)
        AS pct_compra_sobre_carrinho,
    SUM(f.valor_receita) AS receita
FROM fato_evento AS f
JOIN dim_produto     AS p ON p.sk_produto = f.sk_produto
JOIN dim_data        AS d ON d.sk_data = f.sk_data
JOIN dim_tipo_evento AS t ON t.sk_tipo_evento = f.sk_tipo_evento
GROUP BY p.categoria, d.ano, d.mes
ORDER BY d.ano, d.mes, receita DESC, p.categoria;
