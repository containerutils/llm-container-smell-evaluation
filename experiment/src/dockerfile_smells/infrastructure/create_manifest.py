import sys
import csv
import json
import yaml  # type: ignore
import hashlib
import random
from pathlib import Path

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.fixtures.prompt_renderer import render_prompt

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def compute_sha256_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def create_manifest():
    root = get_repo_root()
    services_yaml_path = root / "experiment/config/services.yaml"
    fixtures_dir = root / "experiment/fixtures"
    protocol_dir = root / "experiment/protocol"
    
    protocol_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Load services to get metadata
    with open(services_yaml_path, "r", encoding="utf-8") as f:
        services_config = yaml.safe_load(f)
        
    services = list(services_config["services"].keys()) # ["ad", "payment", "recommendation"]
    models = ["m1", "m2", "m3", "m4"]
    conditions = ["metadata-only", "repository-aware"]
    repetitions = [1, 2, 3, 4, 5]
    
    # Map model keys to anonymized metadata profiles
    
    # Retrieve fixture hashes from manifests
    fixture_hashes = {}
    for s in services:
        manifest_path = fixtures_dir / s / "manifest.json"
        if not manifest_path.exists():
            print(f"[FAILURE] Fixture manifest missing for {s} at {manifest_path}. Run prepare-fixtures first!")
            sys.exit(1)
        with open(manifest_path, "r") as f_man:
            manifest = json.load(f_man)
        fixture_hashes[s] = manifest["fixture_sha256"]
        
    # 2. Build the balanced runs list
    scheduled_runs = []
    
    for s in services:
        for m in models:
            for cond in conditions:
                # Render the exact prompt to get its hash
                prompt_text = render_prompt(s, cond)
                prompt_hash = compute_sha256_hash(prompt_text)
                
                # Fetch metadata task card hash
                metadata_path = fixtures_dir / s / "metadata.yaml"
                with open(metadata_path, "r") as f_meta:
                    meta_hash = compute_sha256_hash(f_meta.read())
                    
                for rep in repetitions:
                    rep_str = f"{rep:02d}"
                    run_id = f"{s}-{m}-{cond}-{rep_str}"
                    
                    scheduled_runs.append({
                        "run_id": run_id,
                        "service": s,
                        "model_code": m,
                        "condition": cond,
                        "repetition": rep,
                        "fixture_sha256": fixture_hashes[s],
                        "prompt_sha256": prompt_hash,
                        "metadata_sha256": meta_hash,
                        "planned_status": "scheduled"
                    })
                    
    # 3. Randomize order with a frozen seed (Luhn-checksum compliant seed 12345)
    random_seed = 12345
    random.seed(random_seed)
    random.shuffle(scheduled_runs)
    
    # 4. Validate Balance
    assert len(scheduled_runs) == 120, f"Balanced run count mismatch! Found {len(scheduled_runs)} (expected 120)"
    
    run_ids = [r["run_id"] for r in scheduled_runs]
    assert len(run_ids) == len(set(run_ids)), "Duplicate run IDs detected inside manifest!"
    
    # Validate category distributions
    service_counts = {}
    model_counts = {}
    condition_counts = {}
    cell_counts = {}
    
    for r in scheduled_runs:
        service_counts[r["service"]] = service_counts.get(r["service"], 0) + 1
        model_counts[r["model_code"]] = model_counts.get(r["model_code"], 0) + 1
        condition_counts[r["condition"]] = condition_counts.get(r["condition"], 0) + 1
        
        cell_key = (r["service"], r["model_code"], r["condition"])
        cell_counts[cell_key] = cell_counts.get(cell_key, 0) + 1
        
    for s, c in service_counts.items():
        assert c == 40, f"Service {s} is not balanced: count {c} (expected 40)"
    for m, c in model_counts.items():
        assert c == 30, f"Model {m} is not balanced: count {c} (expected 30)"
    for cond, c in condition_counts.items():
        assert c == 60, f"Condition {cond} is not balanced: count {c} (expected 60)"
    for cell, c in cell_counts.items():
        assert c == 5, f"Cell {cell} is not balanced: count {c} (expected 5)"
        
    print("[SUCCESS] Balance validation completed: 120 rows perfectly distributed and verified.")
    
    # 5. Output main manifest.csv
    manifest_csv_path = protocol_dir / "manifest.csv"
    fieldnames = [
        "run_id", "service", "model_code", "condition", "repetition",
        "fixture_sha256", "prompt_sha256", "metadata_sha256", "planned_status"
    ]
    
    with open(manifest_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(scheduled_runs)
    print(f"[SUCCESS] Locked and wrote manifest to {manifest_csv_path}")
    
    # 6. Generate 10% Manual Audit Sample (12 runs) using the same seed
    audit_sample = random.sample(scheduled_runs, 12)
    # Sort audit sample by run_id for clean presentation
    audit_sample.sort(key=lambda x: x["run_id"])
    
    audit_csv_path = protocol_dir / "audit-sample.csv"
    with open(audit_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(audit_sample)
    print(f"[SUCCESS] Locked and wrote 10% random audit sample to {audit_csv_path}")

if __name__ == "__main__":
    create_manifest()
