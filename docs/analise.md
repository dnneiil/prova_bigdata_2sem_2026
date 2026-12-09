# Análise dos resultados

Execuções de 09/12/2026, no container do `Dockerfile` (Spark local com 2 núcleos),
sem rede. A escala é o dataset padrão do gerador (seed 42, 5 milhões de eventos).

## 1. Resultados na amostra e em escala

| Estágio | Amostra | Escala | Tempo em escala |
|---|---|---|---:|
| `stream` | view 40, add_to_cart 14, purchase 6 | view 3.002.011, add_to_cart 1.497.651, purchase 500.338 | 34,8 s |
| `nosql` | eletrônicos 4, livros 3, moda 3 | casa 50.240, eletrônicos 50.217, moda 50.167, livros 49.879, esporte 49.497 | 5,2 s |
| `rdd` | 6 usuários com receita | 50 usuários com receita (todos os do domínio, 1000 a 1049) | 42,2 s |
| `sql` | livros 885,52; eletrônicos 679,58; moda 251,16 | casa 25.766.547,13; eletrônicos 25.745.953,17; moda 25.674.345,26; livros 25.315.759,77; esporte 25.076.682,32 | 13,8 s |
| `dw` / `viz` | livros 48,76%, eletrônicos 37,42%, moda 13,83% | casa 20,20%, eletrônicos 20,18%, moda 20,12%, livros 19,84%, esporte 19,66% | < 0,5 s |
| `ml` | acurácia 0,9444 | acurácia 0,8112 | 54,6 s |
| `nlp` | neg 10, neu 3, pos 2 | neg 416.584, neu 416.760, pos 416.656 | 5,8 s |
| `wordcount` | 14 palavras | 18 palavras (o vocabulário inteiro) | 1,7 s |
| `pipeline` | `top_category` = livros | `top_category` = casa | ver seção 5 |

**O que muda entre amostra e escala:** a amostra sugere que livros domina a receita,
com 48,76%. Em escala, as cinco categorias ficam entre 19,66% e 20,20%, porque o gerador
sorteia categoria, produto e tipo de evento com probabilidades fixas (eventos na
proporção 6:3:1, o que dá 60%, 30% e 10%, exatamente o que o `stream` mediu). A
conclusão da amostra (6 compras) é ruído de amostragem. Uma decisão comercial tomada
com base nela estaria errada. Isso reforça o uso da amostra só para validar regras.

## 2. Avaliação crítica do modelo

**Linha de base escolhida: a classe majoritária** ("ninguém compra"), avaliada no mesmo
conjunto de teste. Escolhi essa base porque o rótulo é desbalanceado (10% de compras):
um modelo só é útil se acertar mais que essa regra sem custo nenhum.

| | Amostra | Escala |
|---|---:|---:|
| Linhas de teste | 18 | 1.500.000 |
| Compras no teste | 11,1% | 10,0% |
| **Acurácia do modelo** | **0,9444** | **0,8112** |
| **Acurácia da classe majoritária** | 0,8889 | **0,9000** |
| Precisão da classe "compra" | 1,00 | 0,099 |
| Recall da classe "compra" | 0,50 | 0,110 |
| F1 da classe "compra" | 0,67 | 0,104 |
| Profundidade e folhas da árvore | 4 e 7 | 143 e 644.969 |

**Leitura:**

- **Em escala, o modelo é pior que a linha de base:** acerta 81,1%, contra 90,0% de
  chutar sempre "não compra". A precisão de 9,9% na classe "compra" é igual à taxa de
  compras (10%): quando o modelo diz "compra", acerta tanto quanto um sorteio.
- **Causa:** no gerador, o tipo de evento é sorteado com pesos fixos, sem nenhuma
  relação com `price`, `price_ratio` ou `user_bucket`. Não existe sinal a aprender. A
  árvore sem limite de profundidade decora o treino (645 mil folhas, profundidade 143) e
  erra no teste: é sobreajuste puro.
- **Na amostra, o modelo parece bom (0,9444), mas por acaso:** são 18 linhas de teste. A
  vantagem sobre a linha de base é de 1 acerto (17 contra 16), e o recall de 0,50
  corresponde a 1 compra encontrada de 2. Com tão poucos dados, nenhuma conclusão é
  possível.
- **Conclusão:** com essas features, eu não colocaria o modelo em uso. A acurácia é uma
  métrica enganosa aqui. Para o negócio, o que importa é encontrar compradores (recall e
  precisão da classe positiva, ou AUC-PR).

**O que eu faria:** limitar a árvore (`max_depth`, `min_samples_leaf`) para reduzir o
sobreajuste; usar validação cruzada estratificada; avaliar com AUC-PR e F1; e,
principalmente, criar features com sinal (histórico de compras do usuário, eventos
anteriores na sessão, tempo desde o último carrinho), sem vazar o evento atual.

### Por que `event_type_idx` não pode ser feature

`converteu` é definido como `1 se event_type == "purchase"`, e `event_type_idx` é o
índice do próprio `event_type` (0 = view, 1 = add_to_cart, 2 = purchase). Então
`converteu = (event_type_idx == 2)`: a feature **é o rótulo** com outro nome. Isso é
**vazamento de dados (target leakage)**. Testei: com `event_type_idx`, a acurácia vai a
**1,0000** na amostra e em escala. O modelo aprende uma única regra e não prevê nada. Na
prática, no momento em que se quer prever se o cliente vai comprar, o tipo do evento
ainda não é conhecido. Se fosse, não haveria o que prever.

## 3. Sentimento calculado e `rating`

| Nota | Amostra (neg / neu / pos) | Escala (neg / neu / pos) |
|---:|---|---|
| 1 | 5 / 0 / 0 | 207.701 / 0 / 0 |
| 2 | 5 / 0 / 0 | 208.883 / 0 / 0 |
| 3 | 0 / 3 / 0 | 0 / 416.760 / 0 |
| 4 | 0 / 0 / 2 | 0 / 0 / 208.363 |
| 5 | (nenhuma) | 0 / 0 / 208.293 |

A concordância entre o sentimento e a faixa da nota (1-2 negativo, 3 neutro, 4-5
positivo) é de **100%**: 15 de 15 avaliações na amostra e 1.250.000 de 1.250.000 em
escala. Mas isso **não prova que o léxico é bom**. O gerador usa só **9 frases fixas**
(3 de cada sentimento) e escolhe a nota a partir do sentimento da frase. Conferi as 9
frases: o léxico classifica todas corretamente. Na prática, o teste avalia o léxico
em 9 casos, e não em 1,25 milhão.

## 4. Limitações da abordagem de sentimento e melhorias

| Limitação | Exemplo nos próprios dados ou no léxico | Melhoria |
|---|---|---|
| Sem negação | "nao gostei" conta 1 positivo (`gostei`) e 1 negativo (`nao`): sai neutro | Inverter a polaridade das palavras na janela após uma negação |
| `nao` é tratado como palavra negativa | "nao tive problema" sai negativo | Tratar `nao` como modificador, não como termo |
| Sem flexão nem acentos | "rapido" não casa com `rapida`; "ótima" não casa com `otima` | Normalizar acentos e usar radicais (stemming) |
| Sem intensidade | "muito ruim" sai empatado: `muito` (+1) e `ruim` (−1) dão neutro | Tratar `muito`/`bastante`/`super` como intensificadores, não como positivos |
| Vocabulário fechado | Qualquer palavra fora das 23 do léxico é ignorada; sarcasmo não é detectado | Treinar um classificador com o `rating` como rótulo (as notas existem para 1,25 milhão de avaliações) |
| Sem tamanho do texto | Um texto longo, com um elogio e três críticas, depende só da contagem | Ponderar pela posição (a conclusão costuma vir no fim) |

## 5. Pipeline integrado e ETL em escala

- `pipeline` em escala: **164,4 s**, com `top_category` = casa e as mesmas contagens
  dos estágios isolados.
- ETL local (job da nuvem) sobre os 5 milhões de eventos: **131 s**, com 5.000.000
  eventos lidos, 5.000.000 na silver e 0 na quarentena (250.000 produtos, 0 rejeitados).
  A receita por categoria da gold é igual, centavo a centavo, à do estágio `sql`.
- Funil em escala (gold `funil_por_categoria`): em todas as categorias, cerca de 49,9%
  das visualizações viram carrinho e 33,3% a 33,6% dos carrinhos viram compra. Não há
  categoria com perda anormal, coerente com o gerador, que sorteia o tipo de evento com
  as mesmas probabilidades para todas.
