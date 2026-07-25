# Trust policy for EC2
data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

# --- GENERATION WORKER ROLE ---
resource "aws_iam_role" "generation" {
  name               = "${var.experiment_id}-generation-role"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

# Session Manager access policy attachment
resource "aws_iam_role_policy_attachment" "generation_ssm" {
  role       = aws_iam_role.generation.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# S3 write-only policy for artifacts bucket
resource "aws_iam_policy" "generation_s3" {
  name        = "${var.experiment_id}-generation-s3-policy"
  description = "Allows generation worker to write artifacts to S3"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:PutObjectAcl",
          "s3:GetObject"
        ]
        Resource = "${aws_s3_bucket.artifacts.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.artifacts.arn
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "generation_s3" {
  role       = aws_iam_role.generation.name
  policy_arn = aws_iam_policy.generation_s3.arn
}

# Parameter store SecureString access (least privilege!)
resource "aws_iam_policy" "generation_ssm_params" {
  name        = "${var.experiment_id}-generation-ssm-params"
  description = "Allows generation worker to read only experiment API keys from Parameter Store"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters"
        ]
        Resource = [
          "arn:aws:ssm:${var.aws_region}:*:parameter/dockerfile-study/*"
        ]
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "generation_ssm_params" {
  role       = aws_iam_role.generation.name
  policy_arn = aws_iam_policy.generation_ssm_params.arn
}

resource "aws_iam_instance_profile" "generation" {
  name = "${var.experiment_id}-generation-profile"
  role = aws_iam_role.generation.name
}


# --- EVALUATION WORKER ROLE ---
resource "aws_iam_role" "evaluation" {
  name               = "${var.experiment_id}-evaluation-role"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

resource "aws_iam_role_policy_attachment" "evaluation_ssm" {
  role       = aws_iam_role.evaluation.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# S3 read/write policy for artifacts bucket (no SSM parameter access!)
resource "aws_iam_policy" "evaluation_s3" {
  name        = "${var.experiment_id}-evaluation-s3-policy"
  description = "Allows evaluation worker to read and write artifacts to S3"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:PutObjectAcl"
        ]
        Resource = "${aws_s3_bucket.artifacts.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.artifacts.arn
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "evaluation_s3" {
  role       = aws_iam_role.evaluation.name
  policy_arn = aws_iam_policy.evaluation_s3.arn
}

resource "aws_iam_instance_profile" "evaluation" {
  name = "${var.experiment_id}-evaluation-profile"
  role = aws_iam_role.evaluation.name
}
