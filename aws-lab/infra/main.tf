locals {
  caminho_job = "${path.module}/../job/etl_mercadofacil.py"
  script_s3   = "s3://${var.bucket_name}/scripts/etl_mercadofacil.py"
}

# O recurso nativo aws_s3_bucket é bloqueado por uma SCP do Learner Lab. O bucket é
# criado e removido pela AWS CLI, dentro do ciclo de vida do Terraform: o
# provisioner de "destroy" esvazia e apaga o bucket no terraform destroy.
resource "terraform_data" "bucket" {
  input = {
    nome   = var.bucket_name
    regiao = var.regiao
  }

  provisioner "local-exec" {
    command     = <<-EOT
      set -e
      if ! aws s3api head-bucket --bucket ${self.input.nome} 2>/dev/null; then
        aws s3api create-bucket --bucket ${self.input.nome} --region ${self.input.regiao}
      fi
      aws s3api put-public-access-block --bucket ${self.input.nome} \
        --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
      aws s3api put-bucket-encryption --bucket ${self.input.nome} \
        --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
    EOT
    interpreter = ["bash", "-c"]
  }

  provisioner "local-exec" {
    when        = destroy
    command     = "aws s3 rb s3://${self.input.nome} --force"
    interpreter = ["bash", "-c"]
  }
}

# O script do job é enviado pela CLI e reenviado sempre que o arquivo muda.
resource "terraform_data" "script_job" {
  triggers_replace = [filemd5(local.caminho_job)]

  provisioner "local-exec" {
    command     = "aws s3 cp '${local.caminho_job}' '${local.script_s3}'"
    interpreter = ["bash", "-c"]
  }

  depends_on = [terraform_data.bucket]
}

resource "aws_glue_catalog_database" "gold" {
  name        = "${var.prefixo}_gold"
  description = "Tabelas de negócio (camada gold) da MercadoFacil."
}

resource "aws_glue_job" "etl" {
  name              = "${var.prefixo}-etl"
  role_arn          = var.lab_role_arn
  glue_version      = "4.0"
  worker_type       = var.glue_worker_type
  number_of_workers = var.glue_numero_workers
  timeout           = 60
  max_retries       = 0

  command {
    name            = "glueetl"
    script_location = local.script_s3
    python_version  = "3"
  }

  default_arguments = {
    "--job-language"                     = "python"
    "--entrada"                          = "s3://${var.bucket_name}/raw"
    "--saida"                            = "s3://${var.bucket_name}"
    "--eventos"                          = "s3://${var.bucket_name}/raw/events/"
    "--produtos"                         = "s3://${var.bucket_name}/raw/products/"
    "--enable-metrics"                   = "true"
    "--enable-continuous-cloudwatch-log" = "true"
  }

  depends_on = [terraform_data.script_job]
}

resource "aws_glue_crawler" "gold" {
  name          = "${var.prefixo}-gold-crawler"
  role          = var.lab_role_arn
  database_name = aws_glue_catalog_database.gold.name

  s3_target {
    path = "s3://${var.bucket_name}/gold/receita_por_categoria/"
  }

  s3_target {
    path = "s3://${var.bucket_name}/gold/funil_por_categoria/"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  depends_on = [terraform_data.bucket]
}
