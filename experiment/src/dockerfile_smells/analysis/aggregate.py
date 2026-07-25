import sys
import csv
import json
import polars as pl
from pathlib import Path

# Add src folder to PYTHONPATH dynamically before local imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.scanners.normalizer import (
    deduplicate_unique_cves,
    parse_and_normalize_grype,
    parse_and_normalize_trivy,
)
# Canonical smell ID list shared with the detector suite (single source of truth)
from dockerfile_smells.smells.detectors import SMELL_IDS

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def _load_json(path):
    """Loads a JSON artifact; returns None for missing or corrupt files."""
    try:
        with open(path, "r", encoding="utf-8") as f_in:
            return json.load(f_in)
    except Exception:
        return None

def _count_severities(normalized_vulns):
    crit = sum(1 for v in normalized_vulns if v.get("severity") == "critical")
    high = sum(1 for v in normalized_vulns if v.get("severity") == "high")
    return crit, high

def build_record(manifest_row, run_dir):
    """
    Builds one derived-dataset record for a scheduled run from its raw
    artifacts. Missing or invalid artifacts yield None (missing data) rather
    than fabricated zero/False observations, so failed scans or unevaluated
    runs remain distinguishable from genuinely clean results.
    """
    record = {
        "run_id": manifest_row["run_id"],
        "service": manifest_row["service"],
        "model_code": manifest_row["model_code"],
        "condition": manifest_row["condition"],
        "repetition": int(manifest_row["repetition"]),
        "fixture_sha256": manifest_row["fixture_sha256"],
        "prompt_sha256": manifest_row["prompt_sha256"],
        "metadata_sha256": manifest_row["metadata_sha256"],
        # 'MISSING' marks runs whose outcome.json never materialized. It is
        # deliberately distinct from EXTRACTION_FAILURE (a model behavior).
        "generation_outcome": "MISSING",
        "functional_outcome": "MISSING",
        "cost_usd": None,
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
        "image_size_bytes": None,
        # Hadolint (None = not linted or lint failed)
        "hadolint_total_findings": None,
        "hadolint_distinct_rules": None,
        # Grype scans (None = not scanned or scan failed)
        "grype_total_vulns": None,
        "grype_critical_vulns": None,
        "grype_high_vulns": None,
        # Trivy scans
        "trivy_total_vulns": None,
        "trivy_critical_vulns": None,
        "trivy_high_vulns": None,
        # Smell prevalence (None = smells not evaluated)
        "smell_prevalence": None,
    }
    # Smell columns (None = not evaluated)
    for s_id in SMELL_IDS:
        record[s_id] = None

    # outcome.json
    out_data = _load_json(run_dir / "outcome.json")
    if isinstance(out_data, dict):
        record["generation_outcome"] = out_data.get("generation_outcome", "MISSING")
        record["functional_outcome"] = out_data.get("functional_outcome", "MISSING")
        cost = out_data.get("cost_usd")
        record["cost_usd"] = float(cost) if cost is not None else None
        prompt_tokens = out_data.get("prompt_tokens")
        completion_tokens = out_data.get("completion_tokens")
        record["prompt_tokens"] = int(prompt_tokens) if prompt_tokens is not None else None
        record["completion_tokens"] = int(completion_tokens) if completion_tokens is not None else None
        if record["prompt_tokens"] is not None and record["completion_tokens"] is not None:
            record["total_tokens"] = record["prompt_tokens"] + record["completion_tokens"]
        record["image_size_bytes"] = out_data.get("image_size_bytes")

    # smells.json - only structurally valid detector output is trusted;
    # error markers ({"smell_eval_error": ...}) leave all smell columns None
    smell_data = _load_json(run_dir / "smells.json")
    if isinstance(smell_data, dict) and isinstance(smell_data.get("smells"), dict):
        smell_map = smell_data["smells"]
        for s_id in SMELL_IDS:
            record[s_id] = smell_map.get(s_id)
        prevalence = smell_data.get("metrics", {}).get("prevalence")
        record["smell_prevalence"] = float(prevalence) if prevalence is not None else None

    # hadolint.json - a JSON list is a valid lint report; sentinel dicts or
    # corrupt files stay None
    hado_data = _load_json(run_dir / "hadolint.json")
    if isinstance(hado_data, list):
        record["hadolint_total_findings"] = len(hado_data)
        record["hadolint_distinct_rules"] = len(set(
            f.get("code", "") for f in hado_data if isinstance(f, dict) and f.get("code")
        ))

    # grype.json - must carry a 'matches' list to count as a completed scan.
    # Both scanners are counted from their normalized, unique-CVE-deduplicated
    # representations (ADR 010) so the processing is symmetric across scanners
    # and the unit of analysis is unique CVEs per image.
    grype_data = _load_json(run_dir / "grype.json")
    if isinstance(grype_data, dict) and isinstance(grype_data.get("matches"), list):
        unique_grype = deduplicate_unique_cves(parse_and_normalize_grype(grype_data))
        record["grype_total_vulns"] = len(unique_grype)
        record["grype_critical_vulns"], record["grype_high_vulns"] = _count_severities(unique_grype)

    # trivy.json - must be a report object (Results / SchemaVersion)
    trivy_data = _load_json(run_dir / "trivy.json")
    if isinstance(trivy_data, dict) and ("Results" in trivy_data or "SchemaVersion" in trivy_data):
        unique_trivy = deduplicate_unique_cves(parse_and_normalize_trivy(trivy_data))
        record["trivy_total_vulns"] = len(unique_trivy)
        record["trivy_critical_vulns"], record["trivy_high_vulns"] = _count_severities(unique_trivy)

    return record

def run_aggregation():
    print("==================================================")
    print("      Dockerfile Study - Aggregation Phase       ")
    print("==================================================")
    
    import os
    use_rehearsal_aws = os.environ.get("USE_REHEARSAL_AWS", "").lower() in ("true", "1", "yes") or "--rehearsal-aws" in sys.argv
    
    root = get_repo_root()
    derived_dir = root / "experiment/results/derived"
    
    derived_dir.mkdir(parents=True, exist_ok=True)
    
    if use_rehearsal_aws:
        print("[PROGRESS] Using rehearsal-aws mode for aggregation...")
        raw_dir = root / "experiment/results/raw/rehearsal-aws"
        reader = [
            {"run_id": "rehearsal-ad-m1-metadata-only-01", "service": "ad", "model_code": "m1", "condition": "metadata-only", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-payment-m1-repository-aware-01", "service": "payment", "model_code": "m1", "condition": "repository-aware", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-recommendation-m2-metadata-only-01", "service": "recommendation", "model_code": "m2", "condition": "metadata-only", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-ad-m2-repository-aware-01", "service": "ad", "model_code": "m2", "condition": "repository-aware", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-payment-m3-metadata-only-01", "service": "payment", "model_code": "m3", "condition": "metadata-only", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-recommendation-m3-repository-aware-01", "service": "recommendation", "model_code": "m3", "condition": "repository-aware", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-ad-m4-metadata-only-01", "service": "ad", "model_code": "m4", "condition": "metadata-only", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "rehearsal-payment-m4-repository-aware-01", "service": "payment", "model_code": "m4", "condition": "repository-aware", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "baseline-ad", "service": "ad", "model_code": "baseline", "condition": "baseline", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "baseline-payment", "service": "payment", "model_code": "baseline", "condition": "baseline", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "baseline-recommendation", "service": "recommendation", "model_code": "baseline", "condition": "baseline", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"}
        ]
    else:
        manifest_path = root / "experiment/protocol/manifest.csv"
        raw_dir = root / "experiment/results/raw"
        if not manifest_path.exists():
            print(f"[FAILURE] Manifest file missing at {manifest_path}. Run create-manifest first!")
            sys.exit(1)
            
        with open(manifest_path, "r", encoding="utf-8") as f:
            reader = list(csv.DictReader(f))
        # Append human baselines for final aggregation and summary reporting
        reader += [
            {"run_id": "baseline-ad", "service": "ad", "model_code": "baseline", "condition": "baseline", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "baseline-payment", "service": "payment", "model_code": "baseline", "condition": "baseline", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"},
            {"run_id": "baseline-recommendation", "service": "recommendation", "model_code": "baseline", "condition": "baseline", "repetition": "1", "fixture_sha256": "mock_sha", "prompt_sha256": "mock_sha", "metadata_sha256": "mock_sha"}
        ]
        
    print(f"[PROGRESS] Reading raw run results for {len(reader)} scheduled slots...", flush=True)
    
    rows = []
    
    for manifest_row in reader:
        run_dir = raw_dir / manifest_row["run_id"]
        rows.append(build_record(manifest_row, run_dir))
        
    # Create Polars DataFrame
    # infer_schema_length=None scans all rows before resolving column types,
    # preventing a ComputeError when nullable columns (e.g. smell_prevalence)
    # are None for the first N rows and a concrete value appears only later.
    df = pl.DataFrame(rows, infer_schema_length=None)
    
    # Save as Parquet & CSV derived datasets
    parquet_path = derived_dir / "runs.parquet"
    csv_path = derived_dir / "runs.csv"
    
    df.write_parquet(parquet_path)
    df.write_csv(csv_path)
    
    print(f"\n[SUCCESS] Aggregated {len(rows)} raw records into unified derived datasets:")
    print(f" - Parquet Dataset: {parquet_path}")
    print(f" - CSV Dataset:     {csv_path}")

if __name__ == "__main__":
    run_aggregation()
