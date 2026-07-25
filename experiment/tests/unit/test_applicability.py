import pytest
from pathlib import Path

from dockerfile_smells.smells.applicability import load_smell_applicability

def _write_config(tmp_path, content):
    path = tmp_path / "services.yaml"
    path.write_text(content, encoding="utf-8")
    return path

def test_load_mask_from_config(tmp_path):
    path = _write_config(tmp_path, (
        "services:\n"
        "  alpha:\n"
        "    identifier: alpha\n"
        "  beta:\n"
        "    identifier: beta\n"
        "smell_applicability:\n"
        "  alpha:\n"
        "    not_applicable: [\"S03\", \"S09\"]\n"
        "  beta:\n"
        "    not_applicable: []\n"
    ))
    mask = load_smell_applicability(path)
    assert mask == {"alpha": frozenset({"S03", "S09"}), "beta": frozenset()}

def test_missing_section_yields_empty_mask(tmp_path):
    path = _write_config(tmp_path, "services:\n  alpha:\n    identifier: alpha\n")
    assert load_smell_applicability(path) == {}

def test_unknown_smell_id_rejected(tmp_path):
    path = _write_config(tmp_path, (
        "services:\n"
        "  alpha:\n"
        "    identifier: alpha\n"
        "smell_applicability:\n"
        "  alpha:\n"
        "    not_applicable: [\"S99\"]\n"
    ))
    with pytest.raises(ValueError):
        load_smell_applicability(path)

def test_unknown_service_rejected(tmp_path):
    path = _write_config(tmp_path, (
        "services:\n"
        "  alpha:\n"
        "    identifier: alpha\n"
        "smell_applicability:\n"
        "  ghost:\n"
        "    not_applicable: [\"S03\"]\n"
    ))
    with pytest.raises(ValueError):
        load_smell_applicability(path)

# Protocol freeze guard (ADR 011): the repository's actual mask must match the
# approved per-service applicability decision. Any change to this mask is a
# protocol change and must be reflected here deliberately.
def test_frozen_repo_mask_matches_adr_011():
    services_yaml = Path(__file__).resolve().parents[2] / "config" / "services.yaml"
    mask = load_smell_applicability(services_yaml)
    assert mask == {
        "ad": frozenset({"S03", "S09"}),
        "payment": frozenset(),
        "recommendation": frozenset({"S09"}),
    }
