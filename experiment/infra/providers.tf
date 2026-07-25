provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      ExperimentID = var.experiment_id
      Project      = "RASE-Dockerfile-Study"
      ManagedBy    = "OpenTofu"
    }
  }
}
