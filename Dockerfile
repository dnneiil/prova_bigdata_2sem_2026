# Debian fixado em bookworm: é a versão que oferece o JDK 17 no repositório oficial.
FROM python:3.10-slim-bookworm

# procps: comando "ps", usado pelos scripts do Spark.
# libnss-myhostname: resolve o nome do próprio container mesmo sem rede.
# Usuário 1000: o Spark não inicia com um usuário que não exista na imagem, o que
# ocorreria com "docker run --user 1000". O padrão continua sendo root.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libnss-myhostname openjdk-17-jdk-headless procps \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 mercadofacil \
    && ln -s "$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")" /opt/java

ENV JAVA_HOME=/opt/java \
    LANG=C.UTF-8 \
    TZ=UTC \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# As dependências vêm antes do código para aproveitar o cache de camadas.
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 120 --retries 10 -r requirements.txt

COPY . .
RUN chmod +x run.sh

EXPOSE 8000
CMD ["bash"]
