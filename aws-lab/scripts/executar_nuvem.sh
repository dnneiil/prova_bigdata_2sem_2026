#!/usr/bin/env bash
# Executa o pipeline no AWS Academy Learner Lab, passo a passo.
# Uso: aws-lab/scripts/executar_nuvem.sh <passo>
#   identidade | apply | upload | job | crawler | athena | destroy | tudo
# Pré-requisitos: credenciais do Lab exportadas (AWS Details -> Show) e
# aws-lab/infra/terraform.tfvars preenchido a partir do .example.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
INFRA="$RAIZ/aws-lab/infra"
DADOS="${DADOS:-$RAIZ/aws-lab/data/escala}"
export AWS_DEFAULT_REGION=us-east-1

saida_tf() { terraform -chdir="$INFRA" output -raw "$1"; }
agora() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }

identidade() { echo "[$(agora)]"; aws sts get-caller-identity; }

apply() {
  terraform -chdir="$INFRA" init -input=false
  terraform -chdir="$INFRA" fmt -check
  terraform -chdir="$INFRA" validate
  terraform -chdir="$INFRA" apply -auto-approve
  echo "[$(agora)] apply concluído"
}

upload() {
  local bucket; bucket="$(saida_tf bucket_name)"
  # raw: os arquivos do dataset, sem alteração.
  # Uma pasta por arquivo: cada pasta pode virar uma tabela externa no Athena.
  local arquivo pasta
  for arquivo in events.jsonl products.json events.parquet products.parquet \
      reviews.jsonl features.parquet titles.txt; do
    case "$arquivo" in
      events.jsonl) pasta=events ;;
      products.json) pasta=products ;;
      *) pasta="${arquivo%%.*}_${arquivo##*.}" ;;
    esac
    aws s3 cp "$DADOS/$arquivo" "s3://$bucket/raw/$pasta/$arquivo"
  done
  echo "[$(agora)]"
  aws s3 ls "s3://$bucket/raw/" --recursive --human-readable --summarize
}

job() {
  local nome execucao estado
  nome="$(saida_tf glue_job_name)"
  execucao="$(aws glue start-job-run --job-name "$nome" --query JobRunId --output text)"
  echo "[$(agora)] execução $execucao iniciada"
  while true; do
    estado="$(aws glue get-job-run --job-name "$nome" --run-id "$execucao" \
      --query JobRun.JobRunState --output text)"
    echo "[$(agora)] $estado"
    case "$estado" in
      SUCCEEDED) break ;;
      FAILED|ERROR|TIMEOUT|STOPPED) exit 1 ;;
    esac
    sleep 30
  done
  aws glue get-job-run --job-name "$nome" --run-id "$execucao" \
    --query 'JobRun.{estado:JobRunState,segundos:ExecutionTime,dpu_segundos:DPUSeconds,workers:NumberOfWorkers,tipo:WorkerType,inicio:StartedOn,fim:CompletedOn}'
}

crawler() {
  local nome; nome="$(saida_tf glue_crawler_name)"
  aws glue start-crawler --name "$nome"
  until [ "$(aws glue get-crawler --name "$nome" --query Crawler.State --output text)" = "READY" ]; do
    echo "[$(agora)] crawler em execução"; sleep 20
  done
  aws glue get-tables --database-name "$(saida_tf glue_database_name)" --query 'TableList[].Name'
}

athena() {
  local bucket banco consulta id
  bucket="$(saida_tf bucket_name)"; banco="$(saida_tf glue_database_name)"
  consulta="SELECT category, revenue FROM receita_por_categoria ORDER BY revenue DESC"
  id="$(aws athena start-query-execution --query-string "$consulta" \
    --query-execution-context Database="$banco" \
    --result-configuration OutputLocation="s3://$bucket/athena-resultados/" \
    --query QueryExecutionId --output text)"
  until [[ "$(aws athena get-query-execution --query-execution-id "$id" \
      --query QueryExecution.Status.State --output text)" =~ SUCCEEDED|FAILED|CANCELLED ]]; do sleep 2; done
  echo "[$(agora)]"
  aws athena get-query-execution --query-execution-id "$id" \
    --query 'QueryExecution.{estado:Status.State,bytes:Statistics.DataScannedInBytes,ms:Statistics.EngineExecutionTimeInMillis}'
  aws athena get-query-results --query-execution-id "$id" --output table
}

destroy() {
  terraform -chdir="$INFRA" destroy -auto-approve
  echo "[$(agora)] destroy concluído"
}

case "${1:-}" in
  identidade|apply|upload|job|crawler|athena|destroy) "$1" ;;
  tudo) identidade; apply; upload; job; crawler; athena ;;
  *) echo "uso: $0 identidade|apply|upload|job|crawler|athena|destroy|tudo" >&2; exit 2 ;;
esac
