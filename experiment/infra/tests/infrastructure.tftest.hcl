# OpenTofu Unit/Integration Tests for Study Infrastructure

variables {
  aws_region               = "us-east-1"
  experiment_id            = "dockerfile-smells-unit-test"
  budget_limit             = 150.0
  generation_instance_type = "t3.small"
  evaluation_instance_type = "m7i.xlarge"
}

run "verify_budget_limit" {
  command = plan

  assert {
    condition     = aws_budgets_budget.limit.limit_amount == "150"
    error_message = "CRITICAL: AWS monthly cost budget must equal exactly USD 150!"
  }
}

run "verify_instance_types_and_ttl_behavior" {
  command = plan

  # Enforce cheap instance types to prevent cost explosions
  assert {
    condition     = aws_instance.generation[0].instance_type == "t3.small"
    error_message = "CRITICAL: Generation instance type is set to an unapproved expensive type!"
  }

  assert {
    condition     = aws_instance.evaluation[0].instance_type == "m7i.xlarge"
    error_message = "CRITICAL: Evaluation instance type is set to an unapproved expensive type!"
  }

  # Enforce automatic termination upon TTL shutdown to prevent persistent resource billing
  assert {
    condition     = aws_instance.generation[0].instance_initiated_shutdown_behavior == "terminate"
    error_message = "CRITICAL: Generation instance shutdown behavior is set to 'stop' instead of 'terminate'!"
  }

  assert {
    condition     = aws_instance.evaluation[0].instance_initiated_shutdown_behavior == "terminate"
    error_message = "CRITICAL: Evaluation instance shutdown behavior is set to 'stop' instead of 'terminate'!"
  }
}

run "verify_evaluation_storage_encryption" {
  command = plan

  assert {
    condition     = aws_instance.evaluation[0].root_block_device[0].encrypted == true
    error_message = "CRITICAL: Evaluation worker root block device storage is not encrypted!"
  }

  assert {
    condition     = aws_instance.evaluation[0].root_block_device[0].volume_size == 150
    error_message = "CRITICAL: Evaluation worker root block device volume size must be exactly 150 GB!"
  }

  # Validate generation worker disk encryption and size bounds (max 30 GB)
  assert {
    condition     = aws_instance.generation[0].root_block_device[0].volume_size == 30
    error_message = "CRITICAL: Generation worker root block device size must be exactly 30 GB!"
  }
}

run "verify_s3_public_access_blocked" {
  command = plan

  assert {
    condition     = aws_s3_bucket_public_access_block.artifacts.block_public_acls == true
    error_message = "CRITICAL: S3 Public ACL block is disabled!"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.artifacts.block_public_policy == true
    error_message = "CRITICAL: S3 Public Policy block is disabled!"
  }

  # Complete 4-point S3 block assertions
  assert {
    condition     = aws_s3_bucket_public_access_block.artifacts.ignore_public_acls == true
    error_message = "CRITICAL: S3 ignore public ACLs is disabled!"
  }

  assert {
    condition     = aws_s3_bucket_public_access_block.artifacts.restrict_public_buckets == true
    error_message = "CRITICAL: S3 restrict public buckets is disabled!"
  }
}

run "verify_role_segregation" {
  command = plan

  assert {
    condition     = aws_iam_role.generation.name != aws_iam_role.evaluation.name
    error_message = "CRITICAL: Generation and Evaluation IAM roles must be strictly segregated!"
  }
}
