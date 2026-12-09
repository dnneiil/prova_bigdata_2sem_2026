output "bucket_name" {
  description = "Bucket do data lake."
  value       = terraform_data.bucket.output.nome
}

output "glue_job_name" {
  description = "Nome do Glue Job de ETL."
  value       = aws_glue_job.etl.name
}

output "glue_crawler_name" {
  description = "Nome do crawler da camada gold."
  value       = aws_glue_crawler.gold.name
}

output "glue_database_name" {
  description = "Banco do Data Catalog consultado no Athena."
  value       = aws_glue_catalog_database.gold.name
}

output "s3_camadas" {
  description = "Prefixos das camadas no bucket."
  value = {
    raw        = "s3://${var.bucket_name}/raw/"
    silver     = "s3://${var.bucket_name}/silver/"
    quarentena = "s3://${var.bucket_name}/quarentena/"
    gold       = "s3://${var.bucket_name}/gold/"
  }
}
