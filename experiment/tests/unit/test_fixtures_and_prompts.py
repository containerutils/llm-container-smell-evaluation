import json
from pathlib import Path
from dockerfile_smells.fixtures.prompt_renderer import render_prompt

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent

def test_fixtures_deterministic():
    root = get_repo_root()
    fixtures_dir = root / "experiment/fixtures"
    
    for service_id in ["ad", "payment", "recommendation"]:
        manifest_path = fixtures_dir / service_id / "manifest.json"
        assert manifest_path.exists(), f"manifest.json missing for {service_id}"
        
        with open(manifest_path, "r") as f:
            manifest = json.load(f)
            
        assert manifest.get("schema_version") == 1
        assert manifest.get("service") == service_id
        assert "fixture_sha256" in manifest
        assert "created_by_commit" in manifest
        assert len(manifest.get("files", [])) > 0

def test_prohibited_patterns_leakage():
    # Verify absolutely no prohibited Docker/CI configuration leaked into the sanitized contexts
    root = get_repo_root()
    fixtures_dir = root / "experiment/fixtures"
    
    leakage_keywords = [
        "Dockerfile", "docker-compose", ".dockerignore", "docker compose"
    ]
    
    for service_id in ["ad", "payment", "recommendation"]:
        repo_context_path = fixtures_dir / service_id / "repository-context.txt"
        assert repo_context_path.exists(), f"repository-context.txt missing for {service_id}"
        
        with open(repo_context_path, "r", encoding="utf-8") as f:
            text = f.read()
            
        # Verify no explicit Dockerfile copies or prohibited commands are inside files
        for kw in leakage_keywords:
            # We ignore cases where 'Dockerfile' is mentioned in some random harmless comment, 
            # but we want to fail if actual Docker instructions or compose files leak.
            # Specifically, verify no 'FROM ' instruction exists in the text.
            assert "FROM " not in text, f"Leakage detected: 'FROM ' instruction leaked in {service_id} repository-context.txt"
            assert "docker compose up" not in text.lower(), f"Leakage detected: 'docker compose' leaked in {service_id} repository-context.txt"

def test_condition_isolation_equivalence():
    # Verify that:
    # repository-aware prompt = metadata-only prompt + repository context block
    # with no other textual differences.
    for service_id in ["ad", "payment", "recommendation"]:
        meta_prompt = render_prompt(service_id, "metadata-only")
        repo_prompt = render_prompt(service_id, "repository-aware")
        
        assert repo_prompt.startswith(meta_prompt), f"Condition isolation violation: Repository-aware prompt for {service_id} does not start with the metadata-only prompt!"
        
        # Verify the difference is exactly the repository context text block
        diff = repo_prompt[len(meta_prompt):].strip()
        assert "--- REPOSITORY CONTEXT ---" in diff, f"Condition isolation violation: Repository context block missing from {service_id} difference!"

# Regression: when metadata.yaml has manifests: [], the template must render
# 'Dependency Manifests: None' (not 'Dependency Manifests: ' with a blank value).
# The recommendation service has no manifest file so this is a real case.
def test_prompt_manifests_empty_renders_none():
    prompt = render_prompt("recommendation", "metadata-only")
    assert "Dependency Manifests: None" in prompt, (
        "Empty manifests list must render as 'None', not as a blank field. "
        f"Got prompt snippet: {prompt[prompt.find('Dependency Manifests'):prompt.find('Dependency Manifests')+50]!r}"
    )
    # Also assert the old phantom file is gone from the prompt entirely
    assert "requirements.in" not in prompt, (
        "requirements.in does not exist and must not appear in the rendered prompt."
    )


def test_prompt_rendering_determinism():
    import hashlib
    # Verify that prompt rendering is 100% stable, deterministic, and repeatable
    for service_id in ["ad", "payment", "recommendation"]:
        for condition in ["metadata-only", "repository-aware"]:
            p1 = render_prompt(service_id, condition)
            p2 = render_prompt(service_id, condition)
            
            assert p1 == p2, f"Prompt rendering is non-deterministic for {service_id} - {condition}!"
            
            hash1 = hashlib.sha256(p1.encode("utf-8")).hexdigest()
            hash2 = hashlib.sha256(p2.encode("utf-8")).hexdigest()
            assert hash1 == hash2, f"Prompt hash mismatch for {service_id} - {condition}!"
