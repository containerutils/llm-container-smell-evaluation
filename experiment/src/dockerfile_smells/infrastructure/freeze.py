import os
import sys
import json
import hashlib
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

def hash_directory(directory_path):
    h = hashlib.sha256()
    for root, _, files in sorted(os.walk(directory_path)):
        for file in sorted(files):
            # Skip caches or temp files
            if "__pycache__" in root or file.endswith(".pyc") or file.endswith(".pyo") or file.startswith("."):
                continue
            file_path = Path(root) / file
            h.update(file.encode())
            h.update(calculate_sha256(file_path).encode())
    return h.hexdigest()

def run_freeze():
    print("==================================================")
    print("       Dockerfile Study - Protocol Freeze         ")
    print("==================================================")
    
    root = get_repo_root()
    manifest_path = root / "experiment/protocol/manifest.csv"
    audit_path = root / "experiment/protocol/audit-sample.csv"
    deviations_path = root / "experiment/protocol/deviations.md"
    
    # 1. Require clean git status
    try:
        git_res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root, capture_output=True, text=True, check=True
        )
        if git_res.stdout.strip():
            print("[FAILURE] Cannot freeze protocol: Git repository has dirty/uncommitted files!")
            print(" -> Please commit or stash all changes first.")
            print(git_res.stdout)
            sys.exit(1)
    except Exception as e:
        print(f"[PROGRESS] Git verification warning: {e}")
        
    # 2. Check required assets exist
    required_assets = {
        "services_config": root / "experiment/config/services.yaml",
        "toolchain_lock": root / "experiment/config/toolchain.lock.json",
        "main_manifest": manifest_path,
        "audit_sample": audit_path,
        "shared_prompt": root / "experiment/prompts/shared.txt",
        "meta_prompt_tmpl": root / "experiment/prompts/metadata-only/template.txt",
        "repo_prompt_tmpl": root / "experiment/prompts/repository-aware/template.txt",
        "deviations": deviations_path
    }
    
    for name, path in required_assets.items():
        if not path.exists():
            print(f"[FAILURE] Missing required protocol asset: {name} at {path}")
            print(" -> Run create-manifest / prepare-fixtures first.")
            sys.exit(1)
            
    # 3. Compile SHA-256 signatures
    print("[PROGRESS] Computing cryptographic locks for all experimental definitions...", flush=True)
    freeze_manifest = {
        "schema_version": 1,
        "timestamp": subprocess.run(["date", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout.strip() or "2026-07-22T18:00:00Z",
        "checksums": {}
    }
    
    # Hash individual files
    for name, path in required_assets.items():
        freeze_manifest["checksums"][name] = calculate_sha256(path)
        
    # Hash whole folders (src, smells, tests, harnesses)
    freeze_manifest["checksums"]["source_code"] = hash_directory(root / "experiment/src")
    freeze_manifest["checksums"]["test_suite"] = hash_directory(root / "experiment/tests")
    freeze_manifest["checksums"]["harness_files"] = hash_directory(root / "experiment/harness")
    
    # 4. Write freeze manifest
    freeze_manifest_path = root / "experiment/protocol/freeze-manifest.json"
    with open(freeze_manifest_path, "w", encoding="utf-8") as f:
        json.dump(freeze_manifest, f, indent=2)
        
    print("[SUCCESS] Protocol frozen successfully!")
    print(f" - Locked {len(freeze_manifest['checksums'])} unique experimental parameters.")
    print(f" - Freeze manifest written to {freeze_manifest_path}")
    print(" -> Next step: Create signed git tag (e.g. protocol-v1.0-main).")
    sys.exit(0)

if __name__ == "__main__":
    run_freeze()