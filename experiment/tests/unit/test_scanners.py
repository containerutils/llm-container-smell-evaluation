from dockerfile_smells.scanners.normalizer import parse_and_normalize_grype, parse_and_normalize_trivy

def test_grype_normalization_valid():
    # Mock a valid Grype JSON output matching schema
    mock_grype_data = {
        "matches": [
            {
                "vulnerability": {
                    "id": "CVE-2023-38408",
                    "severity": "Critical",
                    "fix": {
                        "state": "fixed",
                        "versions": ["1.2.3"]
                    }
                },
                "artifact": {
                    "name": "openssh",
                    "version": "1.2.2"
                }
            },
            {
                "vulnerability": {
                    "id": "CVE-2023-1234",
                    "severity": "Negligible",
                    "fix": {
                        "state": "not-fixed"
                    }
                },
                "artifact": {
                    "name": "zlib",
                    "version": "1.1.0"
                }
            }
        ]
    }
    
    normalized = parse_and_normalize_grype(mock_grype_data)
    assert len(normalized) == 2
    
    # Assert first match (Critical)
    assert normalized[0]["cve_id"] == "CVE-2023-38408"
    assert normalized[0]["package_name"] == "openssh"
    assert normalized[0]["installed_version"] == "1.2.2"
    assert normalized[0]["severity"] == "critical"
    assert normalized[0]["fix_available"] is True
    assert normalized[0]["fixed_in_version"] == "1.2.3"
    assert normalized[0]["scanner"] == "grype"
    
    # Assert second match (Negligible -> low)
    assert normalized[1]["cve_id"] == "CVE-2023-1234"
    assert normalized[1]["package_name"] == "zlib"
    assert normalized[1]["installed_version"] == "1.1.0"
    assert normalized[1]["severity"] == "low"
    assert normalized[1]["fix_available"] is False
    assert normalized[1]["fixed_in_version"] == "none"

def test_trivy_normalization_valid():
    # Mock a valid Trivy JSON output matching schema
    mock_trivy_data = {
        "Results": [
            {
                "Target": "alpine (apk)",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-2023-38408",
                        "PkgName": "openssh",
                        "InstalledVersion": "1.2.2",
                        "Severity": "CRITICAL",
                        "FixedVersion": "1.2.3"
                    },
                    {
                        "VulnerabilityID": "CVE-2023-5678",
                        "PkgName": "libssl",
                        "InstalledVersion": "1.1.1t",
                        "Severity": "HIGH",
                        "FixedVersion": ""
                    }
                ]
            }
        ]
    }
    
    normalized = parse_and_normalize_trivy(mock_trivy_data)
    assert len(normalized) == 2
    
    # Assert first match (Critical with fix)
    assert normalized[0]["cve_id"] == "CVE-2023-38408"
    assert normalized[0]["package_name"] == "openssh"
    assert normalized[0]["installed_version"] == "1.2.2"
    assert normalized[0]["severity"] == "critical"
    assert normalized[0]["fix_available"] is True
    assert normalized[0]["fixed_in_version"] == "1.2.3"
    assert normalized[0]["scanner"] == "trivy"
    
    # Assert second match (High without fix)
    assert normalized[1]["cve_id"] == "CVE-2023-5678"
    assert normalized[1]["package_name"] == "libssl"
    assert normalized[1]["installed_version"] == "1.1.1t"
    assert normalized[1]["severity"] == "high"
    assert normalized[1]["fix_available"] is False
    assert normalized[1]["fixed_in_version"] == "none"

def test_normalization_empty_and_corrupt():
    # Test empty input handling
    assert parse_and_normalize_grype("") == []
    assert parse_and_normalize_trivy("") == []
    assert parse_and_normalize_grype(None) == []
    assert parse_and_normalize_trivy(None) == []
    
    # Test corrupt JSON format
    assert parse_and_normalize_grype("{invalid-json}") == []
    assert parse_and_normalize_trivy("{invalid-json}") == []


# ADR 010 (B17): vulnerability counts use unique CVEs per image. The same
# CVE reported for multiple packages collapses to one record, retaining the
# highest severity; distinct CVEs are preserved.
def test_unique_cve_deduplication():
    from dockerfile_smells.scanners.normalizer import deduplicate_unique_cves

    vulns = [
        {"cve_id": "CVE-1", "package_name": "libssl", "severity": "high"},
        {"cve_id": "CVE-1", "package_name": "openssl", "severity": "critical"},
        {"cve_id": "CVE-2", "package_name": "zlib", "severity": "low"},
    ]
    deduped = deduplicate_unique_cves(vulns)

    assert len(deduped) == 2
    by_id = {v["cve_id"]: v for v in deduped}
    assert by_id["CVE-1"]["severity"] == "critical", "highest severity must win"
    assert by_id["CVE-2"]["severity"] == "low"

def test_unique_cve_deduplication_empty_and_identity():
    from dockerfile_smells.scanners.normalizer import deduplicate_unique_cves

    assert deduplicate_unique_cves([]) == []
    distinct = [
        {"cve_id": "CVE-1", "severity": "low"},
        {"cve_id": "CVE-2", "severity": "high"},
    ]
    assert deduplicate_unique_cves(distinct) == distinct


# Regression (B03): the scanner wrappers used to hardcode HOME=/root, which
# broke DB cache resolution for every non-root environment and silently
# turned all scans into failures. The wrappers must preserve the caller's
# HOME; the AWS worker sets HOME=/root explicitly in its SSM commands.
def test_scanner_wrappers_preserve_caller_home(monkeypatch):
    import subprocess
    from types import SimpleNamespace
    from dockerfile_smells.scanners import grype_wrapper, trivy_wrapper
    
    captured = {}
    
    def fake_run(cmd, **kwargs):
        captured["env"] = kwargs.get("env")
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")
    
    monkeypatch.setenv("HOME", "/home/testuser")
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("shutil.which", lambda name: f"/usr/local/bin/{name}")
    
    grype_wrapper.run_grype_scan("img:tag")
    assert captured["env"]["HOME"] == "/home/testuser"
    
    trivy_wrapper.run_trivy_scan("img:tag")
    assert captured["env"]["HOME"] == "/home/testuser"
