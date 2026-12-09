# Visualização

Os gráficos são gerados por [`scripts/gerar_graficos.py`](../scripts/gerar_graficos.py)
a partir das saídas dos estágios `viz` (`dashboard_dataset.csv`) e `nlp`
(`sentiment.csv`), sobre a amostra. Comando:

```bash
python scripts/gerar_graficos.py --saidas <pasta_das_saidas> \
  --reviews data/amostra/reviews.jsonl --destino docs/img
```

O matplotlib fica fora do `requirements.txt` porque é usado só para gerar a
documentação, não pelos estágios corrigidos. Para isso, foi instalado à parte
(`pip install matplotlib==3.8.4`).

Escolhas de forma comuns aos dois: uma cor por significado (azul para receita; vermelho,
cinza e azul para negativo, neutro e positivo), rótulos diretos com os valores, grade
clara e títulos que dizem o que o gráfico mostra.

## Gráfico 1: em que categoria investir?

![Receita por categoria e participação no total](img/receita_por_categoria.png)

- **Pergunta de negócio (Comercial):** quais categorias geram mais receita, e quanto
  cada uma representa do total?
- **Leitura:** livros lidera, com R$ 885,52 (48,76% da receita da amostra), embora
  eletrônicos tenha mais produtos no catálogo (4 contra 3). Investir pela quantidade de
  produtos levaria à categoria errada.
- **Por que barras horizontais:** compara uma única medida entre categorias, e o
  comprimento a partir de zero é a forma mais precisa de comparar magnitudes. Barras
  horizontais deixam os nomes legíveis sem rotação. Ordenei por receita para a posição
  já indicar o ranking. Descartei a pizza: com fatias de 37% e 49%, a diferença entre
  ângulos é mais difícil de ler, e o rótulo já traz o percentual.
- **Ressalva de escala:** no dataset em escala, as 5 categorias ficam entre 19,66% e
  20,20% (ver `analise.md`), porque o gerador sorteia categorias com a mesma
  probabilidade. A diferença da amostra vem do tamanho dela (6 compras).

## Gráfico 2: o sentimento do texto confirma a nota?

![Sentimento calculado pelo léxico em cada nota](img/sentimento_por_nota.png)

- **Pergunta de negócio (Atendimento):** dá para usar o texto das avaliações como sinal
  antecipado de insatisfação, antes de a nota média cair?
- **Leitura:** todas as avaliações de nota 1 e 2 saíram negativas, as de nota 3 saíram
  neutras e as de nota 4 saíram positivas. O léxico concorda com a nota em 15 de 15
  avaliações da amostra (e em 100% das 1,25 milhão em escala, ver `analise.md`).
- **Por que barras empilhadas por nota:** o eixo x é ordinal (notas de 1 a 5), e a
  pergunta é a composição de cada nota. O empilhamento mostra a mistura de sentimentos,
  e o total no topo mostra o volume. As cores seguem a polaridade: vermelho e azul nos
  extremos e cinza no neutro. A legenda e os rótulos evitam depender só da cor.
  Descartei a matriz de confusão em mapa de calor: com 15 avaliações, ela mostraria
  quase só células vazias.
- **Ressalva:** a nota 5 não aparece na amostra (0 avaliações). A concordância perfeita
  se deve ao vocabulário fechado do gerador (9 frases), não à qualidade do léxico.
