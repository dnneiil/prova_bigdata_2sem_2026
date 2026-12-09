# Evidências da execução no Learner Lab

Um print por item, com conta, chaves e tokens **mascarados** e com data e hora
visíveis (os comandos de `scripts/executar_nuvem.sh` imprimem o horário em UTC).
O console deve mostrar `us-east-1`.

| # | Arquivo | Comando |
|---:|---|---|
| 1 | `01-identidade.png` | `aws-lab/scripts/executar_nuvem.sh identidade` (deve mostrar `LabRole` ou `voclabs`) |
| 2 | `02-terraform-apply.png` | `aws-lab/scripts/executar_nuvem.sh apply` |
| 3 | `03-s3-escala.png` | `aws-lab/scripts/executar_nuvem.sh upload` (`--summarize` com o volume) |
| 4 | `04-glue-succeeded.png` | `aws-lab/scripts/executar_nuvem.sh job` (ou console do Glue em `SUCCEEDED`) |
| 5 | `05-athena.png` | `aws-lab/scripts/executar_nuvem.sh athena` (ou console do Athena com o resultado) |
| 6 | `06-terraform-destroy.png` | `aws-lab/scripts/executar_nuvem.sh destroy` |
