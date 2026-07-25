import sys
import subprocess
import yaml  # type: ignore
from pathlib import Path

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.evaluation.harness import evaluate_functional_correctness

from dockerfile_smells.infrastructure.container_cli import get_container_cli

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def get_locked_commit():
    root = get_repo_root()
    lock_path = root / "experiment/config/source.lock.yaml"
    with open(lock_path, "r") as f:
        lock_data = yaml.safe_load(f)
    return lock_data["commit"]

def build_baseline_image(service_id):
    root = get_repo_root()
    commit = get_locked_commit()
    dockerfile = root / f"experiment/baselines/{service_id}/Dockerfile"
    context_dir = root / f"experiment/fixtures/{service_id}/context"
    tag_name = f"experiment-baseline/{service_id}:{commit}"
    
    print(f"[PROGRESS] Building baseline image for {service_id}...")
    
    cli = get_container_cli()
    cmd = [
        cli, "build",
        "--no-cache",
        "--file", str(dockerfile),
        "--tag", tag_name
    ]
    
    # Ad service requires OTEL_JAVA_AGENT_VERSION build arg
    if service_id == "ad":
        cmd += ["--build-arg", "OTEL_JAVA_AGENT_VERSION=2.29.0"]
        
    cmd.append(str(context_dir))
    
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[FAILURE] Failed to build baseline image for {service_id}: {res.stderr.strip()}")
        raise RuntimeError(f"Docker build failed: {res.stderr.strip()}")
        
    print(f"[SUCCESS] Baseline image '{tag_name}' built successfully.")
    return tag_name

def validate_all_baselines():
    # Allow target service via CLI argument
    if len(sys.argv) > 1 and sys.argv[1] in ["ad", "payment", "recommendation"]:
        services = [sys.argv[1]]
    else:
        services = ["ad", "payment", "recommendation"]
    
    for service_id in services:
        print("\n==================================================")
        print(f"[PROGRESS] RUNNING TWO STABILITY PASSES FOR: {service_id.upper()}")
        print("==================================================")
        
        # Build image
        tag_name = build_baseline_image(service_id)
        
        # Stability Pass 1
        print(f"[PROGRESS] Baseline Validation Pass 1/2 for {service_id}...")
        status_1 = evaluate_functional_correctness(service_id, tag_name, f"baseline-verify-1-{service_id}")
        if status_1 != "FUNCTIONAL_SUCCESS":
            print(f"[FAILURE] Baseline validation Pass 1 failed with status: {status_1}")
            sys.exit(1)
            
        # Stability Pass 2
        print(f"[PROGRESS] Baseline Validation Pass 2/2 for {service_id}...")
        status_2 = evaluate_functional_correctness(service_id, tag_name, f"baseline-verify-2-{service_id}")
        if status_2 != "FUNCTIONAL_SUCCESS":
            print(f"[FAILURE] Baseline validation Pass 2 failed with status: {status_2}")
            sys.exit(1)
            
        print(f"[SUCCESS] Baseline service {service_id} passed both validation checks cleanly!")
        
    print("\n[SUCCESS] All upstream reference baselines verified and certified functional.")

if __name__ == "__main__":
    validate_all_baselines()
