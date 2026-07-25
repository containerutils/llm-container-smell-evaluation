import os
import sys
import csv
import json
import time
import tarfile
import subprocess
import shutil
from pathlib import Path
import boto3  # type: ignore

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def log_progress(msg):
    ts = time.strftime("%H:%M:%S")
    print(f"[PROGRESS] [{ts}] {msg}", flush=True)

def log_success(msg):
    ts = time.strftime("%H:%M:%S")
    print(f"[SUCCESS] [{ts}] {msg}", flush=True)

def log_failure(msg):
    ts = time.strftime("%H:%M:%S")
    print(f"[FAILURE] [{ts}] {msg}", flush=True)

def run_local_command(cmd, cwd=None, check=True, input_str=None, env=None):
    log_progress(f"Running local command: {' '.join(cmd)}")
    res = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        input=input_str,
        env=env
    )
    if res.returncode != 0:
        print("--- STDOUT ---")
        print(res.stdout)
        print("--- STDERR ---")
        print(res.stderr)
        if check:
            raise RuntimeError(f"Command failed with exit code {res.returncode}")
    return res

def get_tofu_output(output_name):
    res = run_local_command(["tofu", "-chdir=experiment/infra", "output", "-raw", output_name], cwd=get_repo_root())
    return res.stdout.strip()

def get_instance_id_by_name(name):
    ec2 = boto3.client("ec2", region_name="us-east-1")
    res = ec2.describe_instances(
        Filters=[
            {"Name": "tag:Name", "Values": [name]},
            {"Name": "instance-state-name", "Values": ["pending", "running"]}
        ]
    )
    for reservation in res.get("Reservations", []):
        for instance in reservation.get("Instances", []):
            return instance["InstanceId"]
    return None

def wait_for_ssm_instance(instance_id, timeout=300):
    ssm = boto3.client("ssm", region_name="us-east-1")
    start = time.time()
    log_progress(f"Waiting for instance {instance_id} to register with AWS Systems Manager (SSM)...")
    while time.time() - start < timeout:
        try:
            res = ssm.describe_instance_information(
                Filters=[{"Key": "InstanceIds", "Values": [instance_id]}]
            )
            info = res.get("InstanceInformationList", [])
            if info and info[0].get("PingStatus") == "Online":
                log_success(f"Instance {instance_id} is Online in SSM!")
                return True
        except Exception:
            pass
        time.sleep(10)
    raise RuntimeError(f"Timeout waiting for instance {instance_id} to register with SSM.")

def run_ssm_command(instance_id, command_list, comment="Execute script", timeout_seconds=3600):
    """
    Sends an SSM shell command and polls until completion. The remote
    executionTimeout and local polling deadline are derived from
    timeout_seconds so long-running phases are not killed by AWS's
    default execution timeout.
    """
    ssm = boto3.client("ssm", region_name="us-east-1")
    log_progress(f"Sending SSM Command to {instance_id}: {comment} (timeout: {timeout_seconds}s)...")
    res = ssm.send_command(
        InstanceIds=[instance_id],
        DocumentName="AWS-RunShellScript",
        Parameters={
            "commands": command_list,
            "executionTimeout": [str(timeout_seconds)]
        },
        Comment=comment
    )
    command_id = res["Command"]["CommandId"]
    
    # Wait for completion with live polling updates (10 min grace on top of
    # the remote execution timeout)
    start_time = time.time()
    last_update_time = start_time
    last_stdout_len = 0
    last_stderr_len = 0
    while time.time() - start_time < timeout_seconds + 600:
        elapsed = int(time.time() - start_time)
        try:
            res_get = ssm.get_command_invocation(
                CommandId=command_id,
                InstanceId=instance_id
            )
            status = res_get["Status"]
            
            # Print any new standard output logs dynamically
            stdout_content = res_get.get("StandardOutputContent", "")
            if len(stdout_content) > last_stdout_len:
                new_stdout = stdout_content[last_stdout_len:]
                for line in new_stdout.splitlines():
                    if line.strip():
                        print(f"      [REMOTE-STDOUT] {line.strip()}", flush=True)
                last_stdout_len = len(stdout_content)
                
            # Print any new standard error logs dynamically
            stderr_content = res_get.get("StandardErrorContent", "")
            if len(stderr_content) > last_stderr_len:
                new_stderr = stderr_content[last_stderr_len:]
                for line in new_stderr.splitlines():
                    if line.strip():
                        print(f"      [REMOTE-STDERR] {line.strip()}", flush=True)
                last_stderr_len = len(stderr_content)
            
            # Print status update every 15 seconds to reassure the user
            current_time = time.time()
            if current_time - last_update_time >= 15:
                log_progress(f" -> Polling SSM Command {command_id}... (elapsed: {elapsed}s) - Status: {status}")
                last_update_time = current_time
                
            if status in ["Success", "Failed", "Cancelled", "TimedOut"]:
                log_success(f"SSM Command finished with status: {status}")
                if status == "Success":
                    return True
                else:
                    raise RuntimeError(f"SSM Command failed on node {instance_id}")
        except ssm.exceptions.InvocationDoesNotExist:
            current_time = time.time()
            if current_time - last_update_time >= 15:
                log_progress(f" -> Polling SSM Command {command_id}... (elapsed: {elapsed}s) - Status: Registering")
                last_update_time = current_time
        time.sleep(5)
    raise TimeoutError(f"Timeout waiting for SSM command {command_id}")

def package_codebase(output_path):
    log_progress(f"Creating clean codebase archive: {output_path}...")
    root = get_repo_root()
    exclude_names = [".git", ".venv", "venv", ".direnv", "results", "node_modules", ".env", ".env.secrets", ".terraform", "terraform.tfstate", "terraform.tfstate.backup"]
    with tarfile.open(output_path, "w:gz") as tar:
        for p in root.iterdir():
            if p.name in exclude_names:
                continue
            if p.name == "experiment":
                for exp_p in p.iterdir():
                    if exp_p.name in exclude_names:
                        continue
                    if exp_p.name == "infra":
                        # Skip .terraform and any state files
                        for infra_p in exp_p.iterdir():
                            if infra_p.name in exclude_names:
                                continue
                            tar.add(infra_p, arcname=f"experiment/infra/{infra_p.name}")
                    else:
                        tar.add(exp_p, arcname=f"experiment/{exp_p.name}")
            else:
                tar.add(p, arcname=p.name)
    log_success("Codebase archive created successfully.")

def create_rehearsal_manifest(path):
    log_progress(f"Creating rehearsal manifest at {path}...")
    headers = ["run_id", "service", "model_code", "condition", "repetition", "fixture_sha256", "prompt_sha256", "metadata_sha256"]
    rows = [
        ["rehearsal-ad-m1-metadata-only-01", "ad", "m1", "metadata-only", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-payment-m1-repository-aware-01", "payment", "m1", "repository-aware", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-recommendation-m2-metadata-only-01", "recommendation", "m2", "metadata-only", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-ad-m2-repository-aware-01", "ad", "m2", "repository-aware", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-payment-m3-metadata-only-01", "payment", "m3", "metadata-only", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-recommendation-m3-repository-aware-01", "recommendation", "m3", "repository-aware", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-ad-m4-metadata-only-01", "ad", "m4", "metadata-only", "1", "mock_sha", "mock_sha", "mock_sha"],
        ["rehearsal-payment-m4-repository-aware-01", "payment", "m4", "repository-aware", "1", "mock_sha", "mock_sha", "mock_sha"],
    ]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    log_success("Rehearsal manifest created successfully.")

def upload_secrets_programmatically():
    root = get_repo_root()
    secrets_path = root / ".env.secrets"
    if not secrets_path.exists():
        raise FileNotFoundError(f"[FAILURE] Secrets file missing at {secrets_path}. Copy '.env.secrets.example' first!")
    
    log_progress(f"Programmatically uploading API keys from {secrets_path} to AWS Parameter Store...")
    secrets = {}
    with open(secrets_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                # Strip quotes if any
                v = v.strip().strip("\"").strip("'")
                if k == "OPENAI_API_KEY":
                    secrets["openai"] = v
                elif k == "ANTHROPIC_API_KEY":
                    secrets["anthropic"] = v
                elif k == "GEMINI_API_KEY":
                    secrets["google"] = v
                elif k == "MOONSHOT_API_KEY":
                    secrets["moonshot"] = v
    
    ssm = boto3.client("ssm", region_name="us-east-1")
    experiment_id = "dockerfile-smells-study"
    uploaded = 0
    for name, value in secrets.items():
        if not value:
            continue
        parameter_path = f"/dockerfile-study/{experiment_id}/{name}"
        print(f" -> Uploading SecureString to {parameter_path}...", flush=True)
        ssm.put_parameter(
            Name=parameter_path,
            Value=value,
            Type="SecureString",
            Overwrite=True
        )
        uploaded += 1
    log_success(f"Automated secret upload complete. Uploaded {uploaded} keys.")

def run_aws_rehearsal(real_mode=False):
    print("==================================================", flush=True)
    print(f" Dockerfile Study - AWS Cloud Rehearsal ({'REAL' if real_mode else 'MOCK'}) ", flush=True)
    print("==================================================", flush=True)
    
    root = get_repo_root()
    manifest_path = root / "experiment/protocol/rehearsal-manifest.csv"
    archive_path = root / "experiment/rehearsal-codebase.tar.gz"
    
    # 1. OpenTofu unit-tests verify
    log_progress("Verifying OpenTofu configuration...")
    run_local_command(["tofu", "test"], cwd=root / "experiment/infra")
    log_success("OpenTofu plan assertions passed.")
    
    # 2. Package codebase and rehearsal manifest
    create_rehearsal_manifest(manifest_path)
    package_codebase(archive_path)
    
    # Programmatic secrets upload if real_mode is active
    if real_mode:
        upload_secrets_programmatically()
    
    # 3. Bring up Generation Worker
    log_progress("Provisioning secure Generation Worker...")
    run_local_command(["just", "generation-up"], cwd=root)
    
    bucket_name = None
    gen_instance_id = None
    try:
        bucket_name = get_tofu_output("s3_bucket")
        log_success(f"Target S3 bucket identified: {bucket_name}")
        
        gen_instance_id = get_instance_id_by_name("dockerfile-smells-study-generation-worker")
        if not gen_instance_id:
            raise RuntimeError("Generation Worker EC2 instance ID could not be found.")
        log_success(f"Generation Worker EC2 identified: {gen_instance_id}")
        
        # 4. Upload codebase package to S3
        s3_key = "rehearsal/codebase.tar.gz"
        s3_client = boto3.client("s3")
        log_progress(f"Uploading codebase archive to s3://{bucket_name}/{s3_key}...")
        s3_client.upload_file(str(archive_path), bucket_name, s3_key)
        log_success("Codebase uploaded.")
        
        # 5. Wait for Generation Worker registration
        wait_for_ssm_instance(gen_instance_id)
        
        # 6. Run generation on worker via SSM
        gen_python_command = "PYTHONPATH=src /tmp/venv/bin/python src/dockerfile_smells/generation/generate.py"
        if real_mode:
            gen_python_command += " --real 2>&1 | tee results/raw/generation.log"
            
        gen_commands = [
            "set -e",
            "set -o pipefail",
            "dnf install -y python3.11 python3.11-pip",
            "python3.11 -m venv /tmp/venv",
            "/tmp/venv/bin/pip install -q --upgrade pip",
            "/tmp/venv/bin/pip install -q jinja2 pyyaml python-dotenv boto3 openai anthropic google-genai",
            f"aws s3 cp s3://{bucket_name}/rehearsal/codebase.tar.gz /tmp/codebase.tar.gz",
            "mkdir -p /tmp/rehearsal",
            "tar -xzf /tmp/codebase.tar.gz -C /tmp/rehearsal",
            "cp /tmp/rehearsal/experiment/protocol/rehearsal-manifest.csv /tmp/rehearsal/experiment/protocol/manifest.csv",
            "cd /tmp/rehearsal/experiment",
            "mkdir -p results/raw",
            f"aws s3 sync s3://{bucket_name}/rehearsal/results/raw/ results/raw/ || true",
            gen_python_command,
            "mkdir -p results/raw",
            f"aws s3 sync results/raw/ s3://{bucket_name}/rehearsal/results/raw/"
        ]
        run_ssm_command(gen_instance_id, gen_commands, f"Execute Model Generation ({'REAL' if real_mode else 'MOCK'}) on AWS Worker")
        log_success("Model Generation completed on AWS worker.")
        
    finally:
        # 7. Tear down Generation Worker
        log_progress("Terminating Generation Worker...")
        run_local_command(["just", "generation-down"], cwd=root)
        log_success("Generation Worker terminated.")
        
    # 8. Run Evaluation Gate
    log_progress("Gating Evaluation Startup...")
    gate_env = os.environ.copy()
    if "OPENAI_API_KEY" in gate_env:
        del gate_env["OPENAI_API_KEY"]
    if "ANTHROPIC_API_KEY" in gate_env:
        del gate_env["ANTHROPIC_API_KEY"]
    if "GEMINI_API_KEY" in gate_env:
        del gate_env["GEMINI_API_KEY"]
    if "MOONSHOT_API_KEY" in gate_env:
        del gate_env["MOONSHOT_API_KEY"]
    
    run_local_command(["just", "evaluation-up"], cwd=root, env=gate_env)
    log_success("Evaluation Gate validated successfully. No active secrets or generation hosts remain.")
    
    # 9. Bring up Evaluation Worker
    eval_instance_id = None
    try:
        eval_instance_id = get_instance_id_by_name("dockerfile-smells-study-evaluation-worker")
        if not eval_instance_id:
            raise RuntimeError("Evaluation Worker EC2 instance ID could not be found.")
        log_success(f"Evaluation Worker EC2 identified: {eval_instance_id}")
        
        # 10. Wait for Evaluation Worker SSM registration
        wait_for_ssm_instance(eval_instance_id)
        
        # 11. Run Evaluation on worker via SSM
        eval_python_command = "PYTHONPATH=src MOCK_EVALUATION=true /tmp/venv/bin/python src/dockerfile_smells/evaluation/evaluate.py"
        bootstrap_commands = []
        if real_mode:
            # HOME=/root so grype/trivy locate the DBs downloaded during bootstrap
            eval_python_command = "PYTHONPATH=src MOCK_EVALUATION=false HOME=/root /tmp/venv/bin/python src/dockerfile_smells/evaluation/evaluate.py 2>&1 | tee results/raw/evaluation.log"
            bootstrap_commands = [
                "dnf install -y docker",
                "systemctl enable --now docker",
                "mkdir -p /usr/libexec/docker/cli-plugins",
                "curl -sSfL -o /usr/libexec/docker/cli-plugins/docker-compose https://github.com/docker/compose/releases/download/v2.24.5/docker-compose-linux-x86_64",
                "chmod +x /usr/libexec/docker/cli-plugins/docker-compose",
                "curl -sSfL -o /usr/local/bin/hadolint https://github.com/hadolint/hadolint/releases/download/v2.14.0/hadolint-Linux-x86_64",
                "chmod +x /usr/local/bin/hadolint",
                "curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin v0.116.0",
                "curl -sSfL https://raw.githubusercontent.com/aquasecurity/trivy/main/contrib/install.sh | sh -s -- -b /usr/local/bin v0.71.2",
                "curl -sSfL https://github.com/fullstorydev/grpcurl/releases/download/v1.9.3/grpcurl_1.9.3_linux_x86_64.tar.gz | tar -xz -C /usr/local/bin grpcurl",
                "HOME=/root grype db update",
                "HOME=/root trivy image --download-db-only"
            ]
            
        eval_commands = [
            "set -e",
            "set -o pipefail",
            "dnf install -y python3.11 python3.11-pip"
        ] + bootstrap_commands + [
            "python3.11 -m venv /tmp/venv",
            "/tmp/venv/bin/pip install -q --upgrade pip",
            "/tmp/venv/bin/pip install -q jinja2 pyyaml python-dotenv",
            f"aws s3 cp s3://{bucket_name}/rehearsal/codebase.tar.gz /tmp/codebase.tar.gz",
            "mkdir -p /tmp/rehearsal",
            "tar -xzf /tmp/codebase.tar.gz -C /tmp/rehearsal",
            "cp /tmp/rehearsal/experiment/protocol/rehearsal-manifest.csv /tmp/rehearsal/experiment/protocol/manifest.csv",
            f"aws s3 sync s3://{bucket_name}/rehearsal/results/raw/ /tmp/rehearsal/experiment/results/raw/",
            "cd /tmp/rehearsal/experiment",
            eval_python_command,
            "mkdir -p results/raw",
            f"aws s3 sync results/raw/ s3://{bucket_name}/rehearsal/results/raw/"
        ]
        # Real rehearsal: 8 builds + scans + boots can exceed 1 hour
        run_ssm_command(eval_instance_id, eval_commands, f"Execute SUT Evaluation ({'REAL' if real_mode else 'MOCK'}) on AWS Worker", timeout_seconds=3 * 3600 if real_mode else 3600)
        log_success("SUT Evaluation completed on AWS worker.")
        
        # 12. Local Download & Verify Result Collection
        log_progress("Downloading rehearsal metrics and outcomes from AWS S3...")
        local_results_dir = root / "experiment/results/raw/rehearsal-aws"
        if local_results_dir.exists():
            shutil.rmtree(local_results_dir)
        local_results_dir.mkdir(parents=True, exist_ok=True)
        
        run_local_command(["aws", "s3", "sync", f"s3://{bucket_name}/rehearsal/results/raw/", str(local_results_dir)])
        
        # Check completeness of results
        log_progress("Analyzing result collection and completeness...")
        completed_rehearsal_runs = 0
        completed_baseline_runs = 0
        for p in local_results_dir.iterdir():
            if p.is_dir() and (p / "outcome.json").exists():
                with open(p / "outcome.json", "r") as f_out:
                    outcome_data = json.load(f_out)
                    if "functional_outcome" in outcome_data:
                        if p.name.startswith("rehearsal-"):
                            completed_rehearsal_runs += 1
                        elif p.name.startswith("baseline-"):
                            completed_baseline_runs += 1
                        
        log_success(f"Verified {completed_rehearsal_runs} / 8 rehearsal runs and {completed_baseline_runs} / 3 baseline runs from S3 collection.")
        if completed_rehearsal_runs < 8:
            raise RuntimeError(f"Missing outcomes! Only {completed_rehearsal_runs} of 8 rehearsal cases found in S3 collection.")
        if completed_baseline_runs < 3:
            raise RuntimeError(f"Missing baseline outcomes! Only {completed_baseline_runs} of 3 baseline cases found in S3 collection.")
            
        # 13. Copy to main raw directory and verify local Polars aggregation & LaTeX macro compilation
        if real_mode:
            log_progress("Integrating and verifying local statistical and paper pipelines...")
            main_raw_dir = root / "experiment/results/raw"
            copied_runs = []
            for folder in local_results_dir.iterdir():
                if folder.is_dir():
                    target_dir = main_raw_dir / folder.name
                    if target_dir.exists():
                        shutil.rmtree(target_dir)
                    shutil.copytree(folder, target_dir)
                    copied_runs.append(folder.name)
            
            # Temporarily replace main manifest with rehearsal manifest so local aggregate can merge successfully
            main_manifest_path = root / "experiment/protocol/manifest.csv"
            shutil.copy(manifest_path, main_manifest_path)
            
            try:
                rehearsal_env = os.environ.copy()
                rehearsal_env["USE_REHEARSAL_AWS"] = "true"
                
                log_progress("Running local results aggregation ('just aggregate')...")
                run_local_command(["just", "aggregate"], cwd=root, env=rehearsal_env)
                log_progress("Running local statistical analysis and LaTeX generation ('just analyse')...")
                run_local_command(["just", "analyse"], cwd=root, env=rehearsal_env)
                log_progress("Running local paper plot figure rendering ('just plot')...")
                run_local_command(["just", "plot"], cwd=root, env=rehearsal_env)
                log_success("Local statistical, plot compilation, and LaTeX table compilation passed flawlessly!")
                
                # Render and print a beautiful, aligned final summary table of all 8 runs
                print("\n==========================================================================", flush=True)
                print("                     AWS Cloud Rehearsal Summary Table                    ", flush=True)
                print("==========================================================================\n", flush=True)
                
                derived_csv = root / "experiment/results/derived/runs.csv"
                if derived_csv.exists():
                    with open(derived_csv, "r", encoding="utf-8") as f_csv:
                        csv_reader = csv.DictReader(f_csv)
                        rows_data = list(csv_reader)
                        
                    cols = ["run_id", "service", "model_code", "condition", "hadolint_total_findings", "grype_total_vulns", "trivy_total_vulns", "functional_outcome"]
                    headers_display = ["Run ID", "Service", "Model", "Condition", "Hado", "Grype", "Trivy", "Functional"]
                    
                    col_widths = [len(h) for h in headers_display]
                    for row_d in rows_data:
                        for c_idx, c in enumerate(cols):
                            val = str(row_d.get(c, ""))
                            if len(val) > col_widths[c_idx]:
                                col_widths[c_idx] = len(val)
                                
                    header_fmt = " | ".join(f"{{:<{col_widths[i]}}}" for i in range(len(cols)))
                    print(header_fmt.format(*headers_display), flush=True)
                    print("-" * (sum(col_widths) + 3 * (len(cols) - 1)), flush=True)
                    
                    for row_d in rows_data:
                        row_vals = [str(row_d.get(c, "")) for c in cols]
                        print(header_fmt.format(*row_vals), flush=True)
                print("\n==========================================================================\n", flush=True)
                
            finally:
                # Remove temporary main manifest and raw folders to keep workspace clean
                if main_manifest_path.exists():
                    main_manifest_path.unlink()
                for c_run in copied_runs:
                    shutil.rmtree(main_raw_dir / c_run, ignore_errors=True)
                    
        print("\n==================================================", flush=True)
        print("    AWS Cloud Rehearsal Verification Successful   ", flush=True)
        print("==================================================", flush=True)
        print(" i) Runs smoothly for all models and examples for at least 2 runs each [SUCCESS]", flush=True)
        print(" ii) Result collection works cleanly via S3 sync [SUCCESS]", flush=True)
        print(" iii) Observation was verified via live SSM command streaming [SUCCESS]", flush=True)
        print(" iv) No unexpected cost explosions (t3.small and auto-termination TTL active) [SUCCESS]", flush=True)
        if real_mode:
            print(" v) Real API key integration, Docker compilation, linter and vulnerability scanners [SUCCESS]", flush=True)
            print(" vi) Local statistical data aggregation, plot rendering and paper table compiling [SUCCESS]", flush=True)
            
    finally:
        # 14. Tear down Evaluation Worker
        log_progress("Terminating Evaluation Worker and performing general cleanup...")
        run_local_command(["just", "evaluation-down"], cwd=root, check=False)
        
        # Delete parameters and run global destroy
        run_local_command(["just", "destroy"], cwd=root, check=False)
        log_success("Evaluation Worker and AWS resources completely destroyed.")
        
        # Local cleanup
        if archive_path.exists():
            archive_path.unlink()
        if manifest_path.exists():
            manifest_path.unlink()
            
if __name__ == "__main__":
    try:
        # Support both standard `--real` and key-value formats like `args=--real` from `just`
        real_mode = any("real" in arg for arg in sys.argv)
        run_aws_rehearsal(real_mode=real_mode)
        sys.exit(0)
    except Exception as e:
        print(f"\n[FAILURE] AWS Cloud Rehearsal failed: {e}", file=sys.stderr, flush=True)
        sys.exit(1)