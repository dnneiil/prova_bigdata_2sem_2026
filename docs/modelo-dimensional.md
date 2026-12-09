# Modelo dimensional da MercadoFacil

DDL e consulta em [`modelo-dimensional.sql`](modelo-dimensional.sql). Os dois foram
executados no SQLite com a amostra carregada (`tests/test_modelo_dimensional.py`):
os 60 eventos entram na fato, e a receita por categoria da consulta é igual à do
estágio `sql`.

## Processo de negócio e grão

- **Processo:** a navegação do cliente no marketplace, da visualização à compra.
- **Grão da fato: um evento** (uma visualização, uma adição ao carrinho ou uma compra),
  identificado por `event_id`.

**Por que o evento, e não a compra ou o dia:** o grão mais fino disponível nos dados
permite responder às perguntas das três áreas com a mesma tabela. Comercial soma a
receita das compras, Produto conta cada etapa do funil, e qualquer agregado por dia ou
por categoria pode ser derivado depois. Uma fato só de compras (10% dos eventos)
perderia o funil. Uma fato diária agregada perderia o detalhe por usuário e não
permitiria novos cortes sem recarga.

## Esquema estrela

```
                 dim_data
                    │
dim_usuario ── fato_evento ── dim_produto
                    │
             dim_tipo_evento
```

| Tabela | Tipo | Chave | Atributos | Justificativa |
|---|---|---|---|---|
| `fato_evento` | Fato transacional | `event_id` (dimensão degenerada) + 4 chaves estrangeiras | `ts_evento`, `preco`, `valor_receita`, `qtd_evento` | Um registro por evento |
| `dim_data` | Dimensão conformada | `sk_data` (AAAAMMDD) | ano, trimestre, mês, dia, dia da semana, fim de semana | Os eventos só têm `ts` em epoch; a dimensão evita recalcular datas em cada consulta e permite cortes por calendário |
| `dim_produto` | Dimensão SCD tipo 2 | `sk_produto` (substituta) e `product_id` (natural) | título, marca, categoria, preço de lista, vigência | Preço e categoria de um produto mudam. Com o tipo 2, uma venda antiga continua ligada à categoria da época |
| `dim_usuario` | Dimensão | `sk_usuario` e `user_id` | `user_bucket` | Guarda só um segmento anônimo, sem dados pessoais (minimização, ver `fundamentos.md`) |
| `dim_tipo_evento` | Dimensão pequena | `sk_tipo_evento` | tipo, etapa do funil (1 a 3) | Domínio fixo de 3 valores; a etapa ordena o funil sem `CASE` nas consultas |

**Chaves substitutas** (`sk_*`): desacoplam o DW das chaves da origem e permitem o
histórico do SCD tipo 2. Uma mesma `product_id` pode ter várias linhas em
`dim_produto`, uma por versão.

## Medidas

| Medida | Aditividade | Definição |
|---|---|---|
| `qtd_evento` | Aditiva | Sempre 1. Somada por tipo, dá o funil |
| `valor_receita` | Aditiva | `preco` se o evento é `purchase`, senão 0. Somada, dá a receita sem filtro por tipo |
| `preco` | Não aditiva | Preço praticado no evento. Faz sentido como média ou mínimo, não como soma (somar o preço de visualizações não significa nada) |
| Taxa de conversão | Derivada (não armazenada) | `compras / carrinhos`, calculada na consulta. Guardar a razão impediria somá-la corretamente entre grupos |

`valor_receita` foi separada de `preco` porque a receita é a medida mais usada. Com ela
pronta, a soma não depende de lembrar o filtro `event_type = 'purchase'`.

## Consulta analítica

**Pergunta formulada:** *em cada categoria e mês, que fração das adições ao carrinho
vira compra, e quanto essa categoria fatura?*

**Decisão que ela apoia:** Produto prioriza melhorias no checkout da categoria com a
menor taxa de compra sobre carrinho, ponderando pela receita em jogo.

A consulta (no fim de `modelo-dimensional.sql`) junta a fato a `dim_produto`, `dim_data`
e `dim_tipo_evento`, conta cada etapa com `SUM(CASE ...)`, calcula a taxa com `NULLIF`
para evitar divisão por zero e soma `valor_receita`.

Resultado em escala (pela gold `funil_por_categoria`, que tem a mesma lógica sem o corte
por mês): a taxa de compra sobre carrinho fica entre 33,29% (livros) e 33,55% (casa).
Nos dados sintéticos, nenhuma categoria se destaca. Com dados reais, é essa diferença
que a consulta mostraria.
