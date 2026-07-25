import os
import sys
import json
import shutil
import subprocess
from pathlib import Path

def get_tool_version(cmd_name, version_args=["--version"]):
    path = shutil.which(cmd_name)
    if not path:
        return "not_found", None
    
    try:
        res = subprocess.run([cmd_name] + version_args, capture_output=True, text=True, timeout=15)
        output = (res.stdout or "") + (res.stderr or "")
        first_line = output.strip().split("\n")[0] if output else "unknown_version"
        return "found", first_line
    except Exception as e:
        return "found_error", str(e)

def run_doctor():
    # 1. Determine active paths and repository
    pwd = os.getcwd()
    expected_repo_name = "paper3"
    is_valid_path = Path(pwd).name == expected_repo_name or (Path(pwd) / "justfile").exists()
    
    # Check if Nix environment is active (by checking PATH, environment variables, or python path)
    in_nix = "IN_NIX_SHELL" in os.environ or any("nix" in p for p in sys.path) or shutil.which("nix") is not None
    
    # 2. Check required tools
    required_tools = {
        "just": ["--version"],
        "tofu": ["version"],
        "aws": ["--version"],
        "python3": ["--version"],
        "uv": ["--version"],
        "hadolint": ["--version"],
        "grype": ["version"],
        "trivy": ["--version"],
        "grpcurl": ["-version"],
        "jq": ["--version"],
        "yq": ["--version"],
        "git": ["--version"],
        "cosign": ["version"],
        "latexmk": ["-version"],
    }
    
    tools_status = {}
    errors = []
    
    for tool, args in required_tools.items():
        status, version_info = get_tool_version(tool, args)
        tools_status[tool] = {
            "status": status,
            "version": version_info
        }
        if status == "not_found":
            errors.append(f"Required tool '{tool}' not found in PATH")
        elif tool == "trivy" and version_info and "0.69.4" in version_info:
            errors.append("CRITICAL: Trivy version 0.69.4 is compromised and strictly prohibited!")
            tools_status[tool]["status"] = "prohibited"
            
    # Optional tools (Docker CLI / Compose / Buildx)
    docker_cli_status, docker_cli_version = get_tool_version("docker")
    docker_compose_status, docker_compose_version = get_tool_version("docker-compose")
    docker_buildx_status, docker_buildx_version = get_tool_version("docker", ["buildx", "version"])
    
    # Optional tools (Podman CLI)
    podman_cli_status, podman_cli_version = get_tool_version("podman")
    
    docker_available = False
    if docker_cli_status == "found":
        try:
            res = subprocess.run(["docker", "info"], capture_output=True, timeout=5)
            if res.returncode == 0:
                docker_available = True
        except Exception:
            pass
            
    podman_available = False
    if podman_cli_status == "found":
        try:
            res = subprocess.run(["podman", "info"], capture_output=True, timeout=5)
            if res.returncode == 0:
                podman_available = True
        except Exception:
            pass
            
    # 3. Python environment locks
    uv_lock_exists = os.path.exists("experiment/uv.lock")
    pyproject_exists = os.path.exists("experiment/pyproject.toml")
    python_locked = uv_lock_exists and pyproject_exists
    
    # 4. Git status
    git_clean = False
    git_commit = "unknown"
    git_branch = "unknown"
    if shutil.which("git"):
        try:
            res_status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
            git_clean = res_status.returncode == 0 and res_status.stdout.strip() == ""
            res_commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
            git_commit = res_commit.stdout.strip() if res_commit.returncode == 0 else "unknown"
            res_branch = subprocess.run(["git", "branch", "--show-current"], capture_output=True, text=True)
            git_branch = res_branch.stdout.strip() if res_branch.returncode == 0 else "unknown"
        except Exception:
            pass
            
    # Assemble diagnostic results
    doctor_results = {
        "timestamp": subprocess.run(["date", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout.strip() or "2026-07-20T13:17:00Z",
        "nix_environment_active": in_nix,
        "valid_repository_path": is_valid_path,
        "repository_path": pwd,
        "python_environment_locked": python_locked,
        "git": {
            "branch": git_branch,
            "commit": git_commit,
            "working_tree_clean": git_clean
        },
        "docker": {
            "cli_available": docker_cli_status == "found",
            "cli_version": docker_cli_version,
            "compose_available": docker_compose_status == "found" or podman_cli_status == "found",
            "compose_version": docker_compose_version,
            "buildx_available": docker_buildx_status == "found",
            "buildx_version": docker_buildx_version,
            "daemon_running": docker_available
        },
        "podman": {
            "cli_available": podman_cli_status == "found",
            "cli_version": podman_cli_version,
            "daemon_running": podman_available
        },
        "tools": tools_status,
        "errors": errors,
        "success": len(errors) == 0
    }
    
    # Ensure audit directory exists
    os.makedirs("experiment/results/audit", exist_ok=True)
    with open("experiment/results/audit/local-doctor.json", "w") as f:
        json.dump(doctor_results, f, indent=2)
        
    if errors:
        print("[FAILURE] Doctor validation failed with critical errors:")
        for err in errors:
            print(f" - {err}")
        sys.exit(1)
    else:
        print("[SUCCESS] Doctor validation completed successfully. Diagnosis saved to experiment/results/audit/local-doctor.json")
        sys.exit(0)

if __name__ == "__main__":
    run_doctor()
