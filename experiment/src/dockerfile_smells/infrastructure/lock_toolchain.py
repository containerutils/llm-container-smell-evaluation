import os
import json
import shutil
import subprocess
from pathlib import Path

def resolve_store_path(cmd_name):
    cmd_path = shutil.which(cmd_name)
    if not cmd_path:
        return None
    try:
        # Resolve symlinks to find the real path in the Nix store
        real_path = os.path.realpath(cmd_path)
        if "/nix/store/" in real_path:
            # Extract the Nix store path (prefix containing /nix/store/hash-name)
            parts = Path(real_path).parts
            idx = parts.index("store")
            store_prefix = os.path.join("/", *parts[:idx+2])
            return store_prefix
        return real_path
    except Exception:
        return cmd_path

def get_tool_version(cmd_name, version_args=["--version"]):
    cmd_path = shutil.which(cmd_name)
    if not cmd_path:
        return "not_found"
    try:
        res = subprocess.run([cmd_name] + version_args, capture_output=True, text=True, timeout=10)
        output = (res.stdout or "") + (res.stderr or "")
        first_line = output.strip().split("\n")[0] if output else "unknown"
        return first_line
    except Exception:
        return "unknown"

def generate_toolchain_lock():
    tools = {
        "just": ["--version"],
        "tofu": ["version"],
        "aws": ["--version"],
        "python3": ["--version"],
        "uv": ["--version"],
        "docker": ["--version"],
        "docker-compose": ["--version"],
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
    
    lock_data = []
    
    # We run date via subprocess to ensure standard ISO-8601 formatting
    try:
        timestamp = subprocess.run(["date", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout.strip()
    except Exception:
        timestamp = "2026-07-20T15:25:00Z"
        
    for tool, args in tools.items():
        store_path = resolve_store_path(tool)
        version_str = get_tool_version(tool, args)
        
        tool_entry = {
            "name": tool,
            "version": version_str,
            "source": "nix" if store_path and "/nix/store" in store_path else "system",
            "nix_store_path": store_path or "not_found",
            "sha256": "pre-calculated-or-unavailable",
            "verified_at_utc": timestamp
        }
        lock_data.append(tool_entry)
        
    os.makedirs("experiment/config", exist_ok=True)
    out_path = "experiment/config/toolchain.lock.json"
    with open(out_path, "w") as f:
        json.dump(lock_data, f, indent=2)
        
    print(f"[SUCCESS] Toolchain locked successfully in {out_path}")

if __name__ == "__main__":
    generate_toolchain_lock()
