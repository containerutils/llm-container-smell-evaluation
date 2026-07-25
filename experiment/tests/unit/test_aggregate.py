import json

from dockerfile_smells.analysis.aggregate import build_record, SMELL_IDS
from dockerfile_smells.smells.detectors import evaluate_smells

MANIFEST_ROW = {
    "run_id": "ad-m1-metadata-only-01",
    "service": "ad",
    "model_code": "m1",
    "condition": "metadata-only",
    "repetition": "1",
    "fixture_sha256": "x",
    "prompt_sha256": "y",
    "metadata_sha256": "z",
}

def _write(run_dir, name, payload):
    run_dir.mkdir(parents=True, exist_ok=True)
    with open(run_dir / name, "w", encoding="utf-8") as f:
        if isinstance(payload, str):
            f.write(payload)
        else:
            json.dump(payload, f)

# Regression (B01): the aggregation used to copy only S01-S12, silently
# dropping S13-S15 while smell_prevalence was computed over all 15 smells.
def test_record_contains_every_detector_smell_id(tmp_path):
    run_dir = tmp_path / "run"
    smells = evaluate_smells("FROM ubuntu\nCMD echo")
    _write(run_dir, "smells.json", smells)

    record = build_record(MANIFEST_ROW, run_dir)

    detector_ids = set(smells["smells"].keys())
    assert set(SMELL_IDS) == detector_ids, "SMELL_IDS out of sync with detectors"
    assert detector_ids.issubset(record.keys())
    assert record["S13"] is not None, "S13-S15 must survive aggregation"
    assert record["S14"] is not None
    assert record["S15"] is not None
    assert record["smell_prevalence"] == smells["metrics"]["prevalence"]

# Regression (B04): a scheduled run without artifacts is missing data, not an
# extraction failure with zero smells and zero cost.
def test_missing_run_yields_missing_markers_not_zero_observations(tmp_path):
    record = build_record(MANIFEST_ROW, tmp_path / "does-not-exist")

    assert record["generation_outcome"] == "MISSING"
    assert record["functional_outcome"] == "MISSING"
    assert record["smell_prevalence"] is None
    assert record["S01"] is None
    assert record["hadolint_total_findings"] is None
    assert record["grype_total_vulns"] is None
    assert record["trivy_total_vulns"] is None
    assert record["cost_usd"] is None

# Regression (B02): failed-scan sentinels must aggregate as missing data
# (None), never as 0 vulnerabilities / 0 findings.
def test_failed_scan_sentinels_stay_missing(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "grype.json", {"scan_status": "failed", "error": "no db"})
    _write(run_dir, "trivy.json", {"scan_status": "failed", "error": "no db"})
    _write(run_dir, "hadolint.json", {"scan_status": "failed", "error": "timeout"})

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["grype_total_vulns"] is None
    assert record["trivy_total_vulns"] is None
    assert record["hadolint_total_findings"] is None

def test_corrupt_scan_files_stay_missing(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "grype.json", "{not-json")
    _write(run_dir, "trivy.json", "{not-json")
    _write(run_dir, "hadolint.json", "{not-json")

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["grype_total_vulns"] is None
    assert record["trivy_total_vulns"] is None
    assert record["hadolint_total_findings"] is None

# Regression (B09/B02): a detector crash marker must not read as "no smells".
def test_smell_eval_error_marker_stays_missing(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "smells.json", {"smell_eval_error": "IndexError: ..."})

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["smell_prevalence"] is None
    assert record["S01"] is None

# Genuinely clean, structurally valid reports still count as zero.
def test_valid_empty_reports_count_as_zero(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "grype.json", {"matches": []})
    _write(run_dir, "trivy.json", {"Results": []})
    _write(run_dir, "hadolint.json", "[]")

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["grype_total_vulns"] == 0
    assert record["trivy_total_vulns"] == 0
    assert record["hadolint_total_findings"] == 0

# Regression (B17): grype severities are counted from the normalized records
# (symmetric with trivy), so 'Negligible' maps to 'low' and is not lost.
def test_grype_severities_counted_from_normalized_records(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "grype.json", {"matches": [
        {
            "vulnerability": {"id": "CVE-1", "severity": "Critical",
                              "fix": {"state": "fixed", "versions": ["1"]}},
            "artifact": {"name": "a", "version": "0"},
        },
        {
            "vulnerability": {"id": "CVE-2", "severity": "Negligible",
                              "fix": {"state": "not-fixed"}},
            "artifact": {"name": "b", "version": "0"},
        },
    ]})

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["grype_total_vulns"] == 2
    assert record["grype_critical_vulns"] == 1
    assert record["grype_high_vulns"] == 0

# ADR 010 (B17): the same CVE reported for multiple packages counts once,
# with the highest severity retained; applies to both scanners.
def test_same_cve_across_packages_counted_once(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "grype.json", {"matches": [
        {
            "vulnerability": {"id": "CVE-1", "severity": "High",
                              "fix": {"state": "not-fixed"}},
            "artifact": {"name": "libssl", "version": "1"},
        },
        {
            "vulnerability": {"id": "CVE-1", "severity": "Critical",
                              "fix": {"state": "not-fixed"}},
            "artifact": {"name": "openssl", "version": "1"},
        },
    ]})
    _write(run_dir, "trivy.json", {"Results": [
        {"Vulnerabilities": [
            {"VulnerabilityID": "CVE-1", "PkgName": "libssl",
             "InstalledVersion": "1", "Severity": "HIGH"},
            {"VulnerabilityID": "CVE-1", "PkgName": "openssl",
             "InstalledVersion": "1", "Severity": "HIGH"},
        ]},
    ]})

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["grype_total_vulns"] == 1
    assert record["grype_critical_vulns"] == 1, "highest severity retained"
    assert record["grype_high_vulns"] == 0
    assert record["trivy_total_vulns"] == 1
    assert record["trivy_high_vulns"] == 1

# B19 / ADR 011: not-applicable smells arrive as JSON null and must pass
# through aggregation as None while the mask-adjusted prevalence is kept.
def test_not_applicable_smell_null_passes_through(tmp_path):
    run_dir = tmp_path / "run"
    smells = evaluate_smells(
        'FROM alpine:3.20\nCMD ["sh"]\n',
        not_applicable_smells={"S03", "S09"},
    )
    _write(run_dir, "smells.json", smells)

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["S03"] is None
    assert record["S09"] is None
    assert record["S01"] is not None
    assert record["smell_prevalence"] == smells["metrics"]["prevalence"]

# Regression (B13): a missing pricing entry (cost None) must be preserved as
# missing data instead of crashing or being coerced to 0.0.
def test_none_cost_preserved_and_tokens_summed(tmp_path):
    run_dir = tmp_path / "run"
    _write(run_dir, "outcome.json", {
        "generation_outcome": "GENERATION_SUCCESS",
        "functional_outcome": "FUNCTIONAL_SUCCESS",
        "cost_usd": None,
        "prompt_tokens": 10,
        "completion_tokens": 5,
    })

    record = build_record(MANIFEST_ROW, run_dir)

    assert record["cost_usd"] is None
    assert record["total_tokens"] == 15
    assert record["functional_outcome"] == "FUNCTIONAL_SUCCESS"
