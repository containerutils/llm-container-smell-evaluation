import os
import subprocess
import shutil

def run_grype_scan(image_tag):
    """
    Executes a Grype scan over a local docker image and returns the raw JSON string.
    Ensures that database auto-updates are disabled during evaluation.
    """
    if not shutil.which("grype"):
        raise FileNotFoundError("Grype executable is missing from PATH")
        
    cmd = [
        "grype",
        image_tag,
        "-o", "json"
    ]
    
    # Disable auto-updates and age validation via environment variables.
    # HOME is preserved so Grype finds the invoking user's DB cache; the AWS
    # evaluation worker (root) sets HOME=/root explicitly in its SSM commands.
    env = os.environ.copy()
    env["GRYPE_DB_AUTO_UPDATE"] = "false"
    env["GRYPE_DB_VALIDATE_AGE"] = "false"
    
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)
        if res.returncode != 0:
            # Grype exits with 0 if clean, or if matches found depending on version/config,
            # but sometimes exit codes vary. If we got valid stdout JSON, return it anyway.
            if res.stdout.strip().startswith("{") or res.stdout.strip().startswith("["):
                return res.stdout.strip()
            raise RuntimeError(f"Grype execution failed: {res.stderr.strip()}")
        return res.stdout.strip()
    except Exception as e:
        raise RuntimeError(f"Failed to execute Grype scan: {e}")
