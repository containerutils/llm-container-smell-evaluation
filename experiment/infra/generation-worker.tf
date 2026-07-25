data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023*-kernel-6.1-x86_64"]
  }
}

resource "aws_instance" "generation" {
  count                = var.enable_generation ? 1 : 0
  ami                  = data.aws_ami.al2023.id
  instance_type        = var.generation_instance_type
  subnet_id            = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.workers.id]
  iam_instance_profile = aws_iam_instance_profile.generation.name

  # Enforce IMDSv2 with hop limit of 1
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2
    http_put_response_hop_limit = 1
  }

  instance_initiated_shutdown_behavior = "terminate"

  root_block_device {
    volume_size           = 30
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }

  # Bootstrap user data containing the auto-termination systemd service (8 hours TTL)
  user_data = <<-EOF
              #!/bin/bash
              echo "[PROGRESS] Initializing Generation Worker bootstrap..."
              
              # Set up auto-termination service
              cat <<'SERVICE' > /etc/systemd/system/terminate.service
              [Unit]
              Description=Terminate instance after TTL expiry
              
              [Service]
              Type=oneshot
              ExecStart=/usr/sbin/poweroff
              SERVICE

              cat <<'TIMER' > /etc/systemd/system/terminate.timer
              [Unit]
              Description=Timer for instance auto-termination (8 hours TTL)
              
              [Timer]
              OnBootSec=8h
              Unit=terminate.service
              
              [Install]
              WantedBy=timers.target
              TIMER

              systemctl daemon-reload
              systemctl enable --now terminate.timer
              echo "[SUCCESS] Auto-termination timer enabled (8h TTL)"
              EOF

  tags = {
    Name = "${var.experiment_id}-generation-worker"
  }
}
