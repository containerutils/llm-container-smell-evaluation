import csv
from pathlib import Path

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent

def test_manifest_properties_and_balance():
    root = get_repo_root()
    manifest_path = root / "experiment/protocol/manifest.csv"
    audit_path = root / "experiment/protocol/audit-sample.csv"
    
    assert manifest_path.exists(), "manifest.csv is missing!"
    assert audit_path.exists(), "audit-sample.csv is missing!"
    
    # 1. Read main manifest
    with open(manifest_path, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        
    assert len(reader) == 120, f"Manifest must contain exactly 120 runs (found {len(reader)})"
    
    # Check headers
    expected_headers = [
        "run_id", "service", "model_code", "condition", "repetition",
        "fixture_sha256", "prompt_sha256", "metadata_sha256", "planned_status"
    ]
    for h in expected_headers:
        assert h in reader[0], f"Required header '{h}' is missing from manifest.csv"
        
    # Check categories distributions
    service_counts = {}
    model_counts = {}
    condition_counts = {}
    cell_counts = {}
    
    for r in reader:
        service_counts[r["service"]] = service_counts.get(r["service"], 0) + 1
        model_counts[r["model_code"]] = model_counts.get(r["model_code"], 0) + 1
        condition_counts[r["condition"]] = condition_counts.get(r["condition"], 0) + 1
        
        cell_key = (r["service"], r["model_code"], r["condition"])
        cell_counts[cell_key] = cell_counts.get(cell_key, 0) + 1
        
    # Assert balanced design
    for s, c in service_counts.items():
        assert c == 40, f"Service {s} count is {c} (expected 40)"
    for m, c in model_counts.items():
        assert c == 30, f"Model {m} count is {c} (expected 30)"
    for cond, c in condition_counts.items():
        assert c == 60, f"Condition {cond} count is {c} (expected 60)"
    for cell, c in cell_counts.items():
        assert c == 5, f"Cell {cell} count is {c} (expected 5)"

def test_audit_sample_properties():
    root = get_repo_root()
    audit_path = root / "experiment/protocol/audit-sample.csv"
    
    with open(audit_path, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        
    assert len(reader) == 12, f"Audit sample must contain exactly 12 runs (10% of 120) (found {len(reader)})"
    
    # Assert unique IDs inside audit sample
    run_ids = [r["run_id"] for r in reader]
    assert len(run_ids) == len(set(run_ids)), "Duplicate run IDs detected inside audit-sample.csv"
