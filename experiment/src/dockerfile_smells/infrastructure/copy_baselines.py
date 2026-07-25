import shutil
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

def copy_baselines():
    root = get_repo_root()
    source_dir = root / "experiment/source/opentelemetry-demo"
    baselines_dir = root / "experiment/baselines"
    
    if not source_dir.exists():
        print(f"[FAILURE] Source benchmark directory {source_dir} does not exist! Run prepare-source first.")
        return False
        
    services = {
        "ad": "src/ad/Dockerfile",
        "payment": "src/payment/Dockerfile",
        "recommendation": "src/recommendation/Dockerfile"
    }
    
    source_commit = "b74a7bc7bbe66099c61951f42b24dab8b6f02d18"
    
    for service, rel_path in services.items():
        src_path = source_dir / rel_path
        dest_dir = baselines_dir / service
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dest_dir / "Dockerfile"
        
        # Copy file without modification
        shutil.copy2(src_path, dest_file)
        print(f"[PROGRESS] Copied baseline Dockerfile for {service} to {dest_file}")
        
        # Calculate checksum
        sha256 = calculate_sha256(dest_file)
        
        # Write metadata.json
        metadata = {
            "schema_version": 1,
            "source_commit": source_commit,
            "source_path": rel_path,
            "copied_without_modification": True,
            "sha256": sha256
        }
        
        metadata_file = dest_dir / "metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)
        print(f" - Created metadata.json for {service} (sha256: {sha256})")
        
    print("[SUCCESS] All upstream baselines copied and metadata files created.")
    return True

if __name__ == "__main__":
    copy_baselines()
