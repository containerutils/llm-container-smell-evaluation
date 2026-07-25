import os
import sys
import csv
import json
import time
import tarfile
import subprocess
from pathlib import Path
import boto3  # type: ignore

# Add src folder to PYTHONPATH dynamically before local imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.analysis.outcomes import BUILD_SUCCESS_OUTCOMES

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
                Filters=[{"Key": "InstanceIds", "Values":[instance_id]}]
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
    executionTimeout and the local polling deadline are both derived from
    timeout_seconds so long-running phases (120 Docker builds + scans) are
    not killed by AWS's 1-hour default execution timeout.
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

def run_main_study_aws():
    print("==================================================", flush=True)
    print("      Dockerfile Study - AWS Main Study (REAL)    ", flush=True)
    print("==================================================", flush=True)
    
    root = get_repo_root()
    manifest_path = root / "experiment/protocol/manifest.csv"
    archive_path = root / "experiment/main-study-codebase.tar.gz"
    
    # Assert manifest exists and contains 120 runs (verified freeze status)
    if not manifest_path.exists():
        raise FileNotFoundError(f"[FAILURE] Frozen manifest missing at {manifest_path}. Run create-manifest and freeze first!")
    with open(manifest_path, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
    if len(reader) != 120:
        raise ValueError(f"[FAILURE] Manifest must contain exactly 120 runs for the final study. Found {len(reader)}.")
    
    # 1. OpenTofu unit-tests verify
    log_progress("Verifying OpenTofu configuration...")
    run_local_command(["tofu", "test"], cwd=root / "experiment/infra")
    log_success("OpenTofu plan assertions passed.")
    
    # 2. Package codebase archive
    package_codebase(archive_path)
    
    # 3. Securely upload provider credentials
    upload_secrets_programmatically()
    
    # 3.5. Upload existing local outcomes cache to S3 to enable cloud generation bypass
    local_results_dir = root / "experiment/results/raw"
    if local_results_dir.exists() and any(local_results_dir.iterdir()):
        try:
            bucket_name = get_tofu_output("s3_bucket")
            log_progress(f"Uploading existing local outcomes cache to s3://{bucket_name}/main-study/results/raw/...")
            run_local_command(["aws", "s3", "sync", str(local_results_dir), f"s3://{bucket_name}/main-study/results/raw/"])
            log_success("Local outcomes cache uploaded successfully to S3.")
        except Exception as e:
            log_progress(f"S3 bucket not created yet or upload bypassed: {e}")
    
    # 4. Provision secure cloud Generation Worker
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
        
        # 5. Upload codebase archive to S3
        s3_key = "main-study/codebase.tar.gz"
        s3_client = boto3.client("s3")
        log_progress(f"Uploading codebase archive to s3://{bucket_name}/{s3_key}...")
        s3_client.upload_file(str(archive_path), bucket_name, s3_key)
        log_success("Codebase archive uploaded successfully.")
        
        # 6. Wait for Generation Worker registration
        wait_for_ssm_instance(gen_instance_id)
        
        # 7. Execute generations on remote worker via SSM
        gen_commands = [
            "set -e",
            "set -o pipefail",
            "dnf install -y python3.11 python3.11-pip",
            "python3.11 -m venv /tmp/venv",
            "/tmp/venv/bin/pip install -q --upgrade pip",
            "/tmp/venv/bin/pip install -q jinja2 pyyaml python-dotenv boto3 openai anthropic google-genai",
            f"aws s3 cp s3://{bucket_name}/main-study/codebase.tar.gz /tmp/codebase.tar.gz",
            "mkdir -p /tmp/main-study",
            "tar -xzf /tmp/codebase.tar.gz -C /tmp/main-study",
            "cd /tmp/main-study/experiment",
            "mkdir -p results/raw",
            f"aws s3 sync s3://{bucket_name}/main-study/results/raw/ results/raw/ || true",
            "PYTHONPATH=src /tmp/venv/bin/python src/dockerfile_smells/generation/generate.py --real 2>&1 | tee results/raw/generation.log",
            "mkdir -p results/raw",
            f"aws s3 sync results/raw/ s3://{bucket_name}/main-study/results/raw/"
        ]
        # 120 live model calls: allow up to 4 hours
        run_ssm_command(gen_instance_id, gen_commands, "Execute Main Study Model Generation (REAL) on AWS Worker", timeout_seconds=4 * 3600)
        log_success("Main Study Model Generation completed on AWS worker.")
        
    finally:
        # 8. Teardown Generation Worker
        log_progress("Terminating Generation Worker...")
        run_local_command(["just", "generation-down"], cwd=root)
        log_success("Generation Worker terminated.")
        
    # 9. Run Evaluation Gate
    log_progress("Gating Evaluation Startup...")
    gate_env = os.environ.copy()
    for key in ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "MOONSHOT_API_KEY"]:
        if key in gate_env:
            del gate_env[key]
    run_local_command(["just", "evaluation-up"], cwd=root, env=gate_env)
    log_success("Evaluation Gate validated successfully. No active secrets or generation hosts remain.")
    
    # 10. Provision secure cloud Evaluation Worker
    eval_instance_id = None
    try:
        eval_instance_id = get_instance_id_by_name("dockerfile-smells-study-evaluation-worker")
        if not eval_instance_id:
            raise RuntimeError("Evaluation Worker EC2 instance ID could not be found.")
        log_success(f"Evaluation Worker EC2 identified: {eval_instance_id}")
        
        # 11. Wait for Evaluation Worker SSM registration
        wait_for_ssm_instance(eval_instance_id)
        
        # 12. Run SUT evaluation and reference baselines on worker via SSM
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
            f"aws s3 cp s3://{bucket_name}/main-study/codebase.tar.gz /tmp/codebase.tar.gz",
            "mkdir -p /tmp/main-study",
            "tar -xzf /tmp/codebase.tar.gz -C /tmp/main-study",
            f"aws s3 sync s3://{bucket_name}/main-study/results/raw/ /tmp/main-study/experiment/results/raw/",
            "cd /tmp/main-study/experiment",
            # Durable partial results: sync raw outputs to S3 every 5 minutes in
            # the background so an interruption never destroys completed runs
            # (the evaluation phase is resume-capable).
            f"nohup bash -c 'while true; do aws s3 sync /tmp/main-study/experiment/results/raw/ s3://{bucket_name}/main-study/results/raw/ --quiet; sleep 300; done' >/tmp/background-sync.log 2>&1 & echo $! > /tmp/sync.pid",
            # HOME=/root so grype/trivy locate the DBs downloaded during bootstrap
            "PYTHONPATH=src MOCK_EVALUATION=false HOME=/root /tmp/venv/bin/python src/dockerfile_smells/evaluation/evaluate.py 2>&1 | tee results/raw/evaluation.log",
            "kill $(cat /tmp/sync.pid) || true",
            "mkdir -p results/raw",
            f"aws s3 sync results/raw/ s3://{bucket_name}/main-study/results/raw/"
        ]
        # 120 Docker builds + scans + compose boots: allow up to 12 hours
        run_ssm_command(eval_instance_id, eval_commands, "Execute SUT Evaluation (REAL) on AWS Worker", timeout_seconds=12 * 3600)
        log_success("SUT Evaluation completed on AWS worker.")
        
        # 13. Download raw metrics and outcomes locally from S3
        log_progress("Downloading main-study metrics and outcomes from AWS S3...")
        local_results_dir = root / "experiment/results/raw"
        # We preserve existing local files, syncing raw down cleanly
        run_local_command(["aws", "s3", "sync", f"s3://{bucket_name}/main-study/results/raw/", str(local_results_dir)])
        
        # Verify results completeness
        log_progress("Analyzing result collection and completeness...")
        completed_main_runs = 0
        completed_baseline_runs = 0
        for p in local_results_dir.iterdir():
            if p.is_dir() and (p / "outcome.json").exists():
                with open(p / "outcome.json", "r") as f_out:
                    outcome_data = json.load(f_out)
                    if "functional_outcome" in outcome_data:
                        if p.name.startswith("baseline-"):
                            completed_baseline_runs += 1
                        else:
                            completed_main_runs += 1
                            
        log_success(f"Verified {completed_main_runs} / 120 study runs and {completed_baseline_runs} / 3 baseline runs from S3 collection.")
        if completed_main_runs < 120:
            raise RuntimeError(f"Missing outcomes! Only {completed_main_runs} of 120 main study cases found in S3 collection.")
        if completed_baseline_runs < 3:
            raise RuntimeError(f"Missing baseline outcomes! Only {completed_baseline_runs} of 3 baseline cases found in S3 collection.")
            
        # 14. Local Post-Study Compilation & Validation
        log_progress("Integrating and verifying local statistical and paper pipelines...")
        
        log_progress("Running local results aggregation ('just aggregate')...")
        run_local_command(["just", "aggregate"], cwd=root)
        log_progress("Running local statistical analysis and LaTeX generation ('just analyse')...")
        run_local_command(["just", "analyse"], cwd=root)
        log_progress("Running local paper plot figure rendering ('just plot')...")
        run_local_command(["just", "plot"], cwd=root)
        log_success("Local statistical, plot compilation, and LaTeX table compilation passed flawlessly!")
        
        # 15. Print final study summary table grouped by model and condition for strong observability
        print("\n==========================================================================", flush=True)
        print("                 MAIN STUDY SUMMARY (120 RUNS + BASELINES)                ", flush=True)
        print("==========================================================================\n", flush=True)
        
        derived_csv = root / "experiment/results/derived/runs.csv"
        if derived_csv.exists():
            # Group counts by model_code and condition to present a neat summary
            summaries = {}
            with open(derived_csv, "r", encoding="utf-8") as f_csv:
                reader_csv = csv.DictReader(f_csv)
                for row_d in reader_csv:
                    m = row_d["model_code"]
                    cond = row_d["condition"]
                    key = (m, cond)
                    if key not in summaries:
                        summaries[key] = {"total": 0, "build_succ": 0, "func_succ": 0, "hadolint": 0, "grype": 0, "trivy": 0, "smells": 0.0}
                    
                    summaries[key]["total"] += 1
                    f_out = row_d.get("functional_outcome", "")
                    # Positive build-success definition shared with analyse.py
                    if f_out in BUILD_SUCCESS_OUTCOMES:
                        summaries[key]["build_succ"] += 1
                    if f_out == "FUNCTIONAL_SUCCESS":
                        summaries[key]["func_succ"] += 1
                        
                    if row_d.get("hadolint_total_findings"):
                        summaries[key]["hadolint"] += int(row_d["hadolint_total_findings"])
                    if row_d.get("grype_total_vulns"):
                        summaries[key]["grype"] += int(row_d["grype_total_vulns"])
                    if row_d.get("trivy_total_vulns"):
                        summaries[key]["trivy"] += int(row_d["trivy_total_vulns"])
                    summaries[key]["smells"] += float(row_d.get("smell_prevalence") or 0.0)
            
            headers = ["Model", "Condition", "Builds", "Func Succ", "Mean Hado", "Mean Grype", "Mean Trivy", "Mean Smells"]
            col_widths = [12, 18, 10, 10, 11, 11, 11, 12]
            header_fmt = " | ".join(f"{{:<{col_widths[i]}}}" for i in range(len(headers)))
            print(header_fmt.format(*headers), flush=True)
            print("-" * (sum(col_widths) + 3 * (len(headers) - 1)), flush=True)
            
            for key, stats in sorted(summaries.items()):
                m, cond = key
                tot = stats["total"]
                build_s = stats["build_succ"]
                func_s = stats["func_succ"]
                mean_hado = stats["hadolint"] / tot
                mean_grype = stats["grype"] / build_s if build_s > 0 else 0.0
                mean_trivy = stats["trivy"] / build_s if build_s > 0 else 0.0
                mean_smells = stats["smells"] / tot
                
                print(header_fmt.format(
                    m.upper(), cond,
                    f"{build_s}/{tot}", f"{func_s}/{tot}",
                    f"{mean_hado:.1f}", f"{mean_grype:.1f}", f"{mean_trivy:.1f}",
                    f"{mean_smells:.2f}"
                ), flush=True)
                
        print("\n==========================================================================\n", flush=True)
        
    finally:
        # 16. Terminate cloud Evaluation Worker and global destroy
        log_progress("Terminating Evaluation Worker and performing general cleanup...")
        run_local_command(["just", "evaluation-down"], cwd=root, check=False)
        
        # Delete parameters and run global destroy
        run_local_command(["just", "destroy"], cwd=root, check=False)
        log_success("Evaluation Worker and AWS resources completely destroyed.")
        
        # Local archive cleanup
        if archive_path.exists():
            archive_path.unlink()

if __name__ == "__main__":
    try:
        run_main_study_aws()
        sys.exit(0)
    except Exception as e:
        log_failure(f"AWS Main Study failed: {e}")
        sys.exit(1)
