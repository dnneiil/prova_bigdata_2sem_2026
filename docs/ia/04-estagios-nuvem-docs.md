# Blocos 4 a 16: demais estágios, nuvem e documentação

- **Data:** 09/12/2026
- **Ferramenta:** Claude Code (Claude Opus 5.5)

As mensagens do estudante estão resumidas, assim como as respostas da IA.

## Conversa

**Estudante (resumo):** pediu para retomar o trabalho do dia anterior.

**IA (resumo):** conferiu pelos registros em `docs/` que o trabalho tinha parado ao fim do
Bloco 3 e perguntou se o commit dele já tinha sido feito.

**Estudante (resumo):** respondeu que ainda não, pediu para adiantar os blocos restantes
por causa do prazo de entrega (17h) e pediu as mensagens de commit.

**IA (resumo):** por causa do prazo, o estudante autorizou implementar os blocos restantes
em sequência, sem a pausa de revisão entre eles. A IA manteve a separação por bloco nas
mensagens de commit sugeridas. Implementou os estágios `stream`, `nosql`, `rdd`, `sql`,
`ml`, `nlp`, `dw`, `viz`, `pipeline` e `api`, o job de ETL, o Terraform, os scripts da
nuvem e os documentos. Rodou os testes no container sem rede e executou todos os estágios
e o ETL sobre o dataset em escala (5 milhões de eventos).

## Problemas encontrados pela IA

- A cópia de trabalho do `gerar_dados.py` usada pela IA tinha um erro de sintaxe (faltava
  o `"""` que fecha o docstring do módulo). A IA não alterou o arquivo de referência:
  gerou o dataset em escala com uma cópia temporária corrigida, depois de confirmar que
  ela reproduz a amostra byte a byte. O `gerar_dados.py` do repositório está correto.
- A IA criou por engano um `aws-lab/.gitignore` vazio ao escrever o Terraform. Percebeu
  na revisão e o preencheu com as regras de proteção (estado, `tfvars`, credenciais).
