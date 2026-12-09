variable "regiao" {
  description = "Região do AWS Academy Learner Lab."
  type        = string
  default     = "us-east-1"
}

variable "lab_role_arn" {
  description = "ARN da LabRole (arn:aws:iam::<conta>:role/LabRole). Informe em terraform.tfvars, que não é versionado."
  type        = string

  validation {
    condition     = can(regex("^arn:aws:iam::[0-9]{12}:role/LabRole$", var.lab_role_arn))
    error_message = "Informe o ARN completo da LabRole."
  }
}

variable "bucket_name" {
  description = "Nome globalmente único do bucket do data lake (ex.: mercadofacil-<ra>)."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.bucket_name))
    error_message = "Nome de bucket S3 inválido."
  }
}

variable "prefixo" {
  description = "Prefixo dos recursos do Glue."
  type        = string
  default     = "mercadofacil"
}

variable "glue_worker_type" {
  description = "Tipo de worker do Glue Job."
  type        = string
  default     = "G.1X"
}

variable "glue_numero_workers" {
  description = "Número de workers do Glue Job (mínimo 2)."
  type        = number
  default     = 2
}
