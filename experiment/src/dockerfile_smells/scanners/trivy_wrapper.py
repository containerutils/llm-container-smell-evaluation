import subprocess
import shutil

def run_trivy_scan(image_tag):
    """
    Executes a Trivy scan over a local docker image and returns the raw JSON string.
    Ensures that database auto-updates are disabled during evaluation.
    """
    if not shutil.which("trivy"):
        raise FileNotFoundError("Trivy executable is missing from PATH")
        
    cmd = [
        "trivy",
        "image",
        "--format", "json",
        "--skip-db-update",
        "--offline-scan",
        image_tag
    ]
    
    import os
    # Preserve the caller's HOME so Trivy finds its DB cache for the invoking
    # user. The AWS evaluation worker (root) sets HOME=/root explicitly in its
    # SSM command environment.
    env = os.environ.copy()
    
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)
        if res.returncode != 0:
            if res.stdout.strip().startswith("{") or res.stdout.strip().startswith("["):
                return res.stdout.strip()
            raise RuntimeError(f"Trivy execution failed: {res.stderr.strip()}")
        return res.stdout.strip()
    except Exception as e:
        raise RuntimeError(f"Failed to execute Trivy scan: {e}")
