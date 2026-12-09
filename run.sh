#!/usr/bin/env bash
# Uso: ./run.sh <estagio> --input <entrada> --output <saida>
#      ./run.sh api --input <diretorio> [--port <porta>]
set -euo pipefail

# Pasta deste script. O "cd" ocorre em um subshell, então o diretório atual do
# usuário não muda e os caminhos relativos que ele informou continuam válidos.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export PYTHONPATH="$DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1

# Sem rede, o nome da máquina pode não ser resolvido: o Spark usa o loopback.
export SPARK_LOCAL_IP=127.0.0.1
export SPARK_LOCAL_HOSTNAME=localhost

exec python3 -m mercadofacil.cli "$@"
