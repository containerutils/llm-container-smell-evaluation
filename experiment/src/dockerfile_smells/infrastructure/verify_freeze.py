import os
import sys
import json
import hashlib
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
            if "__pycache__" in root or file.endswith(".pyc") or file.endswith(".pyo") or file.startswith("."):
                continue
            file_path = Path(root) / file
            h.update(file.encode())
            h.update(calculate_sha256(file_path).encode())
    return h.hexdigest()

def run_verify_freeze():
    print("==================================================")
    print("       Dockerfile Study - Verify Freeze           ")
    print("==================================================")
    
    root = get_repo_root()
    freeze_manifest_path = root / "experiment/protocol/freeze-manifest.json"
    
    if not freeze_manifest_path.exists():
        print("[FAILURE] Protocol freeze manifest is missing!")
        print(" -> Please run 'just freeze' first to freeze the protocol.")
        sys.exit(1)
        
    with open(freeze_manifest_path, "r", encoding="utf-8") as f:
        freeze_data = json.load(f)
        
    frozen_checksums = freeze_data.get("checksums", {})
    
    # Define files/directories to verify
    required_assets = {
        "services_config": root / "experiment/config/services.yaml",
        "toolchain_lock": root / "experiment/config/toolchain.lock.json",
        "main_manifest": root / "experiment/protocol/manifest.csv",
        "audit_sample": root / "experiment/protocol/audit-sample.csv",
        "shared_prompt": root / "experiment/prompts/shared.txt",
        "meta_prompt_tmpl": root / "experiment/prompts/metadata-only/template.txt",
        "repo_prompt_tmpl": root / "experiment/prompts/repository-aware/template.txt",
        "deviations": root / "experiment/protocol/deviations.md"
    }
    
    mismatches = []
    
    # 1. Verify individual files
    for name, path in required_assets.items():
        if not path.exists():
            mismatches.append(f"Missing file: {name} at {path}")
            continue
        current_hash = calculate_sha256(path)
        frozen_hash = frozen_checksums.get(name)
        if current_hash != frozen_hash:
            mismatches.append(f"Checksum mismatch for file: {name} (expected {frozen_hash}, got {current_hash})")
            
    # 2. Verify folders
    folders_to_check = {
        "source_code": root / "experiment/src",
        "test_suite": root / "experiment/tests",
        "harness_files": root / "experiment/harness"
    }
    
    for name, path in folders_to_check.items():
        if not path.exists():
            mismatches.append(f"Missing folder: {name} at {path}")
            continue
        current_hash = hash_directory(path)
        frozen_hash = frozen_checksums.get(name)
        if current_hash != frozen_hash:
            mismatches.append(f"Checksum mismatch for folder: {name} (expected {frozen_hash}, got {current_hash})")
            
    if mismatches:
        print("[FAILURE] Protocol Freeze Verification FAILED! The following parameters have deviated:")
        for mis in mismatches:
            print(f" - {mis}")
        sys.exit(1)
    else:
        print("[SUCCESS] Protocol Freeze Verification successful! All parameters are 100% compliant and unchanged.")
        sys.exit(0)

if __name__ == "__main__":
    run_verify_freeze()