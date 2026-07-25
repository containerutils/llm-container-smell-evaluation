resource "aws_instance" "evaluation" {
  count                = var.enable_evaluation ? 1 : 0
  ami                  = data.aws_ami.al2023.id
  instance_type        = var.evaluation_instance_type
  subnet_id            = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.workers.id]
  iam_instance_profile = aws_iam_instance_profile.evaluation.name

  # Enforce IMDSv2 with hop limit of 1
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2
    http_put_response_hop_limit = 1
  }

  instance_initiated_shutdown_behavior = "terminate"

  # Bootstrap user data containing:
  # 1. 48-hour auto-termination TTL
  # 2. iptables firewall rule blocking container bridge networks from accessing IMDSv2 IP
  user_data = <<-EOF
              #!/bin/bash
              echo "[PROGRESS] Initializing Evaluation Worker bootstrap..."
              
              # Install iptables if not present
              dnf install -y iptables
              
              # Block Docker bridge networks (typically 172.17.0.0/16 or similar) from accessing IMDSv2
              # Standard rule: block any traffic forwarding/routing to 169.254.169.254 from non-host sources
              iptables -A FORWARD -d 169.254.169.254 -j REJECT
              echo "[SUCCESS] Host firewall rule enabled blocking bridged container network access to IMDSv2"
              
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
              Description=Timer for instance auto-termination (48 hours TTL)
              
              [Timer]
              OnBootSec=48h
              Unit=terminate.service
              
              [Install]
              WantedBy=timers.target
              TIMER

              systemctl daemon-reload
              systemctl enable --now terminate.timer
              echo "[SUCCESS] Auto-termination timer enabled (48h TTL)"
              EOF

  # EBS Volume sizing of at least 150 GB (Section 42: evaluation worker root_volume_gb: 150)
  root_block_device {
    volume_size           = 150
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }

  tags = {
    Name = "${var.experiment_id}-evaluation-worker"
  }
}
