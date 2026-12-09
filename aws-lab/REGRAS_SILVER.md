# Regras da camada silver

Implementadas em [`job/etl_mercadofacil.py`](job/etl_mercadofacil.py) e testadas
com registros defeituosos em [`../tests/test_etl.py`](../tests/test_etl.py).

## Princípios

- **Nada se perde em silêncio:** cada linha lida vai para a silver ou para a
  `quarentena/`, com o motivo. O job falha se `lidos ≠ silver + quarentena`.
- **Leitura como texto:** os campos são lidos como `string` (`primitivesAsString`)
  e validados por expressão regular antes da conversão. Assim, `"abc"` em
  `user_id` vira motivo de rejeição, e não um nulo silencioso do cast.
- **Um motivo por registro:** vale a primeira regra violada, na ordem da tabela.
- **Valores monetários em `DECIMAL(18,2)`:** somas exatas na gold.

## Eventos (`events.jsonl` → `silver/events`, particionada por `ano_mes`)

| Ordem | Regra | Motivo gravado | Por quê |
|---:|---|---|---|
| 1 | Linha que não é JSON válido | `json_invalido` | Não há como recuperar os campos |
| 2 | `event_id`, `user_id`, `product_id`, `event_type`, `price` ou `ts` nulo ou vazio | `<campo>_nulo` | Todos são necessários para receita, funil e deduplicação |
| 3 | `user_id` não inteiro | `user_id_nao_inteiro` | Chave de usuário |
| 4 | `product_id` não inteiro | `product_id_nao_inteiro` | Chave de junção com o catálogo |
| 5 | `ts` não inteiro | `ts_nao_inteiro` | Epoch em segundos |
| 6 | `event_type` fora de `view`, `add_to_cart`, `purchase` | `event_type_fora_do_dominio` | Domínio fixo do funil |
| 7 | `price` não numérico | `price_nao_numerico` | Não pode ser somado |
| 8 | `price ≤ 0` | `price_nao_positivo` | Preço zero ou negativo distorce a receita |
| 9 | `ts < 0` | `ts_negativo` | Data anterior a 1970 é erro de origem |
| 10 | `event_id` repetido | `duplicata_event_id` | Mantém a ocorrência de menor `ts` (desempate pela ordem de leitura); as demais vão para a quarentena |

Tipos na silver: `event_id string`, `user_id bigint`, `product_id bigint`,
`event_type string`, `price decimal(18,2)`, `ts bigint`, `event_date date` (UTC) e `ano_mes string` (partição, `AAAA-MM`).

**Datas futuras não são rejeitadas:** o gerador cria um evento por minuto a partir
de 01/01/2024, e com 5 milhões de eventos a série chega a 2033. Uma regra de "data
no futuro" descartaria dados legítimos deste dataset.

## Produtos (`products.json` → `silver/products`)

| Ordem | Regra | Motivo gravado |
|---:|---|---|
| 1 | Registro que não é JSON válido | `json_invalido` |
| 2 | `product_id`, `category` ou `price` nulo ou vazio | `<campo>_nulo` |
| 3 | `product_id` não inteiro | `product_id_nao_inteiro` |
| 4 | `price` não numérico | `price_nao_numerico` |
| 5 | `price ≤ 0` | `price_nao_positivo` |
| 6 | `product_id` repetido | `duplicata_product_id` (mantém a primeira ocorrência do arquivo) |

`brand` e `title` podem ser nulos: não entram em nenhuma métrica da gold.

## Quarentena

`quarentena/events` e `quarentena/products` guardam os campos originais como texto,
a coluna `_corrompido` (a linha bruta, quando o JSON é inválido) e `motivo`. Com
isso, dá para contar rejeições por motivo e corrigir a origem.

## Resultado nos dados reais

O gerador não cria registros inválidos. Na amostra (60 eventos e 10 produtos), 0
registros foram para a quarentena. As regras são exercitadas pelo teste, que tem
9 eventos e 4 produtos defeituosos de propósito: 6 eventos e 2 produtos rejeitados,
cada um com o motivo esperado.
