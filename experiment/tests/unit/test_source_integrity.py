import json
import yaml  # type: ignore
import hashlib
import subprocess
import pytest
from pathlib import Path

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent

def calculate_sha256(file_path):
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def test_source_lock_format():
    root = get_repo_root()
    lock_path = root / "experiment/config/source.lock.yaml"
    assert lock_path.exists(), "source.lock.yaml is missing"
    
    with open(lock_path, "r") as f:
        data = yaml.safe_load(f)
        
    assert data is not None
    assert data.get("schema_version") == 1
    assert data.get("repository") == "open-telemetry/opentelemetry-demo"
    assert data.get("release") == "2.2.0"
    assert data.get("commit") == "b74a7bc7bbe66099c61951f42b24dab8b6f02d18"
    assert "retrieved_at_utc" in data
    assert "archive_sha256" in data

def test_source_checkout_commit_and_clean():
    root = get_repo_root()
    source_dir = root / "experiment/source/opentelemetry-demo"
    if not source_dir.exists():
        pytest.skip("Source checkout absent in public-data package (run 'just prepare-source' to fetch).")
    
    # 1. Verify correct checked-out commit
    res_commit = subprocess.run(
        ["git", "-C", str(source_dir), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True
    )
    assert res_commit.stdout.strip() == "b74a7bc7bbe66099c61951f42b24dab8b6f02d18", "source checkout commit mismatch!"
    
    # 2. Verify no uncommitted modifications in checkout
    res_status = subprocess.run(
        ["git", "-C", str(source_dir), "status", "--porcelain"],
        capture_output=True, text=True, check=True
    )
    assert res_status.stdout.strip() == "", "source checkout contains uncommitted modifications!"

def test_baselines_match_exactly():
    root = get_repo_root()
    source_dir = root / "experiment/source/opentelemetry-demo"
    if not source_dir.exists():
        pytest.skip("Source checkout absent in public-data package (run 'just prepare-source' to fetch).")
    baselines_dir = root / "experiment/baselines"
    
    services = {
        "ad": "src/ad/Dockerfile",
        "payment": "src/payment/Dockerfile",
        "recommendation": "src/recommendation/Dockerfile"
    }
    
    for service, rel_path in services.items():
        src_path = source_dir / rel_path
        dest_path = baselines_dir / service / "Dockerfile"
        meta_path = baselines_dir / service / "metadata.json"
        
        assert src_path.exists(), f"Source file missing: {rel_path}"
        assert dest_path.exists(), f"Copied baseline missing for: {service}"
        assert meta_path.exists(), f"Metadata JSON missing for: {service}"
        
        # Verify copied file matches original byte-for-byte
        assert calculate_sha256(src_path) == calculate_sha256(dest_path), f"Baseline Dockerfile mismatch for: {service}"
        
        # Verify metadata matches
        with open(meta_path, "r") as f:
            meta = json.load(f)
            
        assert meta.get("schema_version") == 1
        assert meta.get("source_commit") == "b74a7bc7bbe66099c61951f42b24dab8b6f02d18"
        assert meta.get("source_path") == rel_path
        assert meta.get("copied_without_modification") is True
        assert meta.get("sha256") == calculate_sha256(dest_path)
