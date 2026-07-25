output "vpc_id" {
  value       = aws_vpc.main.id
  description = "The ID of the VPC"
}

output "s3_bucket" {
  value       = aws_s3_bucket.artifacts.id
  description = "The S3 bucket name for raw generation artifacts"
}

output "generation_worker_role" {
  value       = aws_iam_role.generation.name
  description = "The IAM role name of the generation worker"
}

output "evaluation_worker_role" {
  value       = aws_iam_role.evaluation.name
  description = "The IAM role name of the evaluation worker"
}
