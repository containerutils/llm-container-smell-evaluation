import os
import sys
import yaml  # type: ignore
import hashlib
import json
import subprocess
from pathlib import Path

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def calculate_sha256(file_path):
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def prepare_source():
    root = get_repo_root()
    
    # 1. Load source.lock.yaml
    lock_path = root / "experiment/config/source.lock.yaml"
    if not lock_path.exists():
        print(f"[FAILURE] Source lock file {lock_path} does not exist!")
        sys.exit(1)
        
    with open(lock_path, "r") as f:
        lock_data = yaml.safe_load(f)
        
    locked_commit = lock_data["commit"]
    repo_url = "https://github.com/" + lock_data["repository"] + ".git"
    
    # 2. Determine target path
    target_dir = root / "experiment/source/opentelemetry-demo"
    
    # Ensure intermediate directories exist
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    
    # 3. Clone if absent
    if not target_dir.exists():
        print("[PROGRESS] experiment/source/opentelemetry-demo is absent. Checking for root clone...")
        root_clone = root / "opentelemetry-demo"
        if root_clone.exists() and (root_clone / ".git").exists():
            print(f"[PROGRESS] Found local root clone. Cloning locally from {root_clone} to save network bandwidth...")
            try:
                subprocess.run(["git", "clone", "--local", str(root_clone), str(target_dir)], check=True)
            except Exception as e:
                print(f"[FAILURE] Local clone failed: {e}. Falling back to remote clone...")
                subprocess.run(["git", "clone", repo_url, str(target_dir)], check=True)
        else:
            print(f"[PROGRESS] Cloning from remote {repo_url}...")
            subprocess.run(["git", "clone", repo_url, str(target_dir)], check=True)
            
    # 4. Fetch and checkout exact commit
    try:
        print(f"[PROGRESS] Fetching locked commit {locked_commit}...")
        subprocess.run(["git", "-C", str(target_dir), "fetch", "origin", locked_commit], check=True)
        print(f"[PROGRESS] Checking out locked commit {locked_commit}...")
        subprocess.run(["git", "-C", str(target_dir), "checkout", "--force", locked_commit], check=True)
        
        # Clean any untracked files/folders
        subprocess.run(["git", "-C", str(target_dir), "clean", "-ffdx"], check=True)
    except Exception as e:
        print(f"[FAILURE] Failed to fetch or checkout locked commit: {e}")
        sys.exit(1)
        
    # 5. Verify commit matches
    res_commit = subprocess.run(["git", "-C", str(target_dir), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    active_commit = res_commit.stdout.strip()
    if active_commit != locked_commit:
        print(f"[FAILURE] Verified commit mismatch! Expected: {locked_commit}, Active: {active_commit}")
        sys.exit(1)
    else:
        print(f"[SUCCESS] Verified checked-out commit matches source lock: {active_commit}")
        
    # 6. Verify target Dockerfiles exist
    target_files = [
        "src/ad/Dockerfile",
        "src/payment/Dockerfile",
        "src/recommendation/Dockerfile"
    ]
    
    manifest_files = []
    for rel_path in target_files:
        full_path = target_dir / rel_path
        if not full_path.exists():
            print(f"[FAILURE] Required benchmark file is missing from source checkout: {rel_path}")
            sys.exit(1)
        else:
            sha256 = calculate_sha256(full_path)
            manifest_files.append({
                "path": rel_path,
                "bytes": os.path.getsize(full_path),
                "sha256": sha256
            })
            print(f" - Found {rel_path} (bytes: {os.path.getsize(full_path)}, sha256: {sha256})")
            
    # 7. Create source manifest
    manifest_data = {
        "schema_version": 1,
        "repository": lock_data["repository"],
        "commit": locked_commit,
        "files": manifest_files
    }
    
    manifest_path = root / "experiment/source/source-manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest_data, f, indent=2)
    print(f"[SUCCESS] Generated deterministic source manifest at {manifest_path}")

if __name__ == "__main__":
    prepare_source()
