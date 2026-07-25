variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "Primary AWS region for cloud workers"
}

variable "experiment_id" {
  type        = string
  default     = "dockerfile-smells-study"
  description = "Unique identifier for this experimental run"
}

variable "budget_limit" {
  type        = number
  default     = 150.0
  description = "Cost ceiling budget in USD"
}

variable "generation_instance_type" {
  type        = string
  default     = "t3.small"
  description = "Instance type for the generation worker"
}

variable "evaluation_instance_type" {
  type        = string
  default     = "m7i.xlarge"
  description = "Instance type for the evaluation worker"
}

variable "enable_generation" {
  type        = bool
  default     = true
  description = "Enable provisioning of the generation worker"
}

variable "enable_evaluation" {
  type        = bool
  default     = true
  description = "Enable provisioning of the evaluation worker"
}

variable "subscriber_email" {
  type        = string
  default     = "anonymous@peerreview.org"
  description = "Subscriber email address for AWS budget alerts (anonymized by default)"
}
