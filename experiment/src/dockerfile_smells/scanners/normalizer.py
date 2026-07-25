import json

def normalize_grype_match(match):
    """
    Normalizes a single match entry from Grype's JSON output.
    """
    vulnerability = match.get("vulnerability", {})
    artifact = match.get("artifact", {})
    
    cve_id = vulnerability.get("id", "unknown-cve")
    package_name = artifact.get("name", "unknown-package")
    installed_version = artifact.get("version", "unknown-version")
    
    # Severity normalization
    raw_severity = vulnerability.get("severity", "unknown").lower()
    if raw_severity in ["critical", "high", "medium", "low"]:
        severity = raw_severity
    elif raw_severity == "negligible":
        severity = "low"
    else:
        severity = "unknown"
        
    # Fix information
    fix = vulnerability.get("fix", {})
    fix_state = fix.get("state", "not-fixed")
    fix_available = fix_state == "fixed"
    fixed_in = ", ".join(fix.get("versions", [])) if fix_available else "none"
    
    return {
        "cve_id": cve_id,
        "package_name": package_name,
        "installed_version": installed_version,
        "severity": severity,
        "fix_available": fix_available,
        "fixed_in_version": fixed_in,
        "scanner": "grype"
    }

def normalize_trivy_vuln(vuln):
    """
    Normalizes a single vulnerability entry from Trivy's JSON output.
    """
    cve_id = vuln.get("VulnerabilityID", "unknown-cve")
    package_name = vuln.get("PkgName", "unknown-package")
    installed_version = vuln.get("InstalledVersion", "unknown-version")
    
    # Severity normalization
    raw_severity = vuln.get("Severity", "unknown").lower()
    if raw_severity in ["critical", "high", "medium", "low"]:
        severity = raw_severity
    else:
        severity = "unknown"
        
    # Fix information
    fixed_version = vuln.get("FixedVersion", "").strip()
    fix_available = fixed_version != ""
    fixed_in = fixed_version if fix_available else "none"
    
    return {
        "cve_id": cve_id,
        "package_name": package_name,
        "installed_version": installed_version,
        "severity": severity,
        "fix_available": fix_available,
        "fixed_in_version": fixed_in,
        "scanner": "trivy"
    }

_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "unknown": 0}

def deduplicate_unique_cves(normalized_vulns):
    """
    Reduces normalized vulnerability records to one record per unique CVE id.
    Protocol decision (ADR 010, 2026-07-23): the unit of analysis for
    vulnerability counts is unique CVEs per image, not per-package
    vulnerability instances, so the same CVE reported for multiple packages
    or scan targets counts once. When duplicate records disagree on severity,
    the highest severity is retained (conservative tie-break). Insertion
    order of first occurrence is preserved.
    """
    best = {}
    for vuln in normalized_vulns:
        cve_id = vuln.get("cve_id", "unknown-cve")
        current = best.get(cve_id)
        if current is None:
            best[cve_id] = vuln
            continue
        new_rank = _SEVERITY_RANK.get(vuln.get("severity", "unknown"), 0)
        current_rank = _SEVERITY_RANK.get(current.get("severity", "unknown"), 0)
        if new_rank > current_rank:
            best[cve_id] = vuln
    return list(best.values())

def parse_and_normalize_grype(raw_json_str):
    """
    Parses Grype raw JSON string and returns a list of normalized vulnerabilities.
    """
    if not raw_json_str:
        return []
    try:
        if isinstance(raw_json_str, str):
            if not raw_json_str.strip():
                return []
            data = json.loads(raw_json_str)
        else:
            data = raw_json_str
        matches = data.get("matches", [])
        return [normalize_grype_match(m) for m in matches]
    except Exception:
        return []

def parse_and_normalize_trivy(raw_json_str):
    """
    Parses Trivy raw JSON string and returns a list of normalized vulnerabilities.
    """
    if not raw_json_str:
        return []
    try:
        if isinstance(raw_json_str, str):
            if not raw_json_str.strip():
                return []
            data = json.loads(raw_json_str)
        else:
            data = raw_json_str
        results = data.get("Results", [])
        vulns = []
        for result in results:
            for v in result.get("Vulnerabilities", []):
                vulns.append(normalize_trivy_vuln(v))
        return vulns
    except Exception:
        return []
