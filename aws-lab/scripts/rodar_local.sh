#!/usr/bin/env bash
# Executa o job de ETL localmente (no container), com entrada e saída em disco.
# Uso: aws-lab/scripts/rodar_local.sh <pasta_raw> <pasta_saida>
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export SPARK_LOCAL_IP=127.0.0.1 SPARK_LOCAL_HOSTNAME=localhost
export PYSPARK_SUBMIT_ARGS="${PYSPARK_SUBMIT_ARGS:---driver-memory 4g pyspark-shell}"
exec python3 "$DIR/aws-lab/job/etl_mercadofacil.py" --entrada "$1" --saida "$2"
