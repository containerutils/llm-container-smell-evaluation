import os
import sys
import time
import subprocess
from pathlib import Path

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.evaluation.oracles import (
    verify_ad_service,
    verify_payment_service,
    verify_recommendation_service
)
from dockerfile_smells.infrastructure.container_cli import get_container_cli, get_compose_cmd
def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_cmd(cmd, env_updates=None):
    env = os.environ.copy()
    if env_updates:
        env.update(env_updates)
    res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return res

def start_harness(service_id, sut_image, project_name):
    root = get_repo_root()
    compose_file = root / f"experiment/harness/{service_id}.compose.yaml"
    
    print(f"[PROGRESS] Starting Compose SUT cluster '{project_name}' with SUT_IMAGE='{sut_image}'...")
    cmd = get_compose_cmd(project_name, compose_file) + [
        "up",
        "--detach",
        "--no-build",
        "--force-recreate",
        "--wait"
    ]
    
    res = run_cmd(cmd, {"SUT_IMAGE": sut_image})
    if res.returncode != 0:
        print(f"[FAILURE] Failed to start Docker Compose cluster: {res.stderr.strip()}")
        raise RuntimeError(f"Docker Compose up failed: {res.stderr.strip()}")
        
    print("[SUCCESS] Compose SUT cluster started successfully.")
    return True

def stop_harness(service_id, project_name):
    root = get_repo_root()
    compose_file = root / f"experiment/harness/{service_id}.compose.yaml"
    
    print(f"[PROGRESS] Tearing down Compose SUT cluster '{project_name}'...")
    cmd = get_compose_cmd(project_name, compose_file) + [
        "down",
        "--volumes",
        "--remove-orphans"
    ]
    
    # We supply a fallback env var to avoid compose validation warnings
    res = run_cmd(cmd, {"SUT_IMAGE": "dummy-teardown"})
    if res.returncode != 0:
        print(f"[FAILURE] Failed to tear down Docker Compose cluster: {res.stderr.strip()}")
        return False
        
    print("[SUCCESS] Compose SUT cluster torn down and cleaned.")
    return True

def check_sut_running(project_name):
    # Returns True if the 'sut' container in the project is currently running
    cli = get_container_cli()
    cmd = [
        cli, "ps",
        "--filter", f"label=com.docker.compose.project={project_name}",
        "--filter", "label=com.docker.compose.service=sut",
        "--filter", "status=running",
        "--quiet"
    ]
    res = run_cmd(cmd)
    return res.returncode == 0 and res.stdout.strip() != ""

def evaluate_functional_correctness(service_id, sut_image, project_name="exp-test-run"):
    """
    Implements Milestone M5 runtime operations:
    1. Start SUT + support services.
    2. Run Oracle (gRPC GetAds, Charge, or ListRecommendations).
    3. Wait 5 seconds (post-test liveness).
    4. Verify SUT is still running.
    5. Clean up.

    Failure modes are classified by pipeline phase rather than by matching
    exception message substrings:
    - Startup phase (compose up) errors -> STARTUP_TIMEOUT / STARTUP_FAILURE
    - Oracle / post-RPC liveness errors -> RPC_FAILURE
    """
    if service_id not in ("ad", "payment", "recommendation"):
        # Harness misconfiguration is a programming error, not an SUT outcome
        raise ValueError(f"Unknown service ID: {service_id}")
        
    try:
        # Step 1: Start (startup-phase failures classified here)
        try:
            start_harness(service_id, sut_image, project_name)
        except Exception as e:
            print(f"[FAILURE] SUT startup failed: {e}")
            err_msg = str(e).lower()
            # Avoid matching '--wait' in the compose command string
            if "timed out" in err_msg or "timeout" in err_msg:
                return "STARTUP_TIMEOUT"
            return "STARTUP_FAILURE"
            
        # Steps 2-4: Oracle and post-test liveness (RPC-phase failures)
        try:
            print("[PROGRESS] Invoking business RPC Oracle...")
            if service_id == "ad":
                verify_ad_service()
            elif service_id == "payment":
                verify_payment_service()
            elif service_id == "recommendation":
                verify_recommendation_service()
                
            print("[PROGRESS] Waiting 5 seconds for post-test liveness check...")
            time.sleep(5)
            
            if not check_sut_running(project_name):
                raise AssertionError("SUT container exited or crashed shortly after executing the business RPC!")
        except Exception as e:
            # AssertionError: oracle contract or liveness violated.
            # RuntimeError: grpcurl invocation failed (including RPC timeouts).
            # Startup already succeeded, so these are RPC-phase failures.
            print(f"[FAILURE] Functional evaluation failed: {e}")
            return "RPC_FAILURE"
            
        print("[SUCCESS] SUT passed post-test liveness verification.")
        return "FUNCTIONAL_SUCCESS"
        
    finally:
        # Step 5: Always clean up, even when start_harness raised before setting
        # 'started', because compose may have partially created containers/networks.
        stop_harness(service_id, project_name)
