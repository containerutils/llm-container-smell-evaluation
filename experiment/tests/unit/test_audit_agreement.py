import polars as pl
import pytest

from dockerfile_smells.analysis.audit_agreement import (
    audit_macros,
    compute_agreement,
    render_agreement_table,
)
from dockerfile_smells.smells.detectors import SMELL_IDS

def make_runs_df(rows):
    """Builds a minimal runs dataframe with run_id and S01-S15 columns."""
    data = {"run_id": [r["run_id"] for r in rows]}
    for smell_id in SMELL_IDS:
        data[smell_id] = [r.get(smell_id) for r in rows]
    return pl.DataFrame(data)

def make_labels(entries):
    return pl.DataFrame(
        {
            "run_id": [e[0] for e in entries],
            "smell_id": [e[1] for e in entries],
            "label": [e[2] for e in entries],
        }
    )

# Perfect agreement yields 100% and kappa 1.0 when both categories occur.
def test_perfect_agreement():
    runs = make_runs_df([{"run_id": "r1", "S01": True, "S02": False}])
    labels = make_labels([("r1", "S01", "present"), ("r1", "S02", "absent")])

    result = compute_agreement(labels, runs)
    assert result is not None
    assert result["judgments"] == 2
    assert result["agreement_pct"] == 100.0
    assert result["kappa"] == pytest.approx(1.0)
    assert result["applicability_mismatches"] == 0

# A known 2x2 confusion matrix: 8 agreements out of 10 with balanced
# marginals gives kappa = (0.8 - 0.5) / (1 - 0.5) = 0.6.
def test_kappa_known_confusion_matrix():
    rows = []
    entries = []
    # 4 both-present, 4 both-absent, 1 manual-only, 1 detector-only
    detector = [True] * 4 + [False] * 4 + [False] + [True]
    manual = ["present"] * 4 + ["absent"] * 4 + ["present"] + ["absent"]
    for i, (det, man) in enumerate(zip(detector, manual)):
        run_id = f"r{i}"
        rows.append({"run_id": run_id, "S01": det})
        entries.append((run_id, "S01", man))

    result = compute_agreement(make_labels(entries), make_runs_df(rows))
    assert result is not None
    assert result["agreement_pct"] == pytest.approx(80.0)
    assert result["kappa"] == pytest.approx(0.6)
    assert result["per_smell"][0]["smell_id"] == "S01"
    assert result["per_smell"][0]["disagreements"] == 2

# Kappa is undefined (None) when both raters use a single category.
def test_kappa_undefined_for_degenerate_marginals():
    runs = make_runs_df([{"run_id": "r1", "S14": True}, {"run_id": "r2", "S14": True}])
    labels = make_labels([("r1", "S14", "present"), ("r2", "S14", "present")])

    result = compute_agreement(labels, runs)
    assert result is not None
    assert result["agreement_pct"] == 100.0
    assert result["kappa"] is None
    assert audit_macros(result)["AuditKappa"] == "n/a"

# not_applicable labels must line up with null detector verdicts; mismatches
# in either direction are counted as applicability mismatches.
def test_applicability_mismatch_counting():
    runs = make_runs_df(
        [{"run_id": "r1", "S01": True, "S03": None, "S09": True, "S02": None}]
    )
    labels = make_labels(
        [
            ("r1", "S01", "present"),
            ("r1", "S03", "not_applicable"),  # consistent: detector null
            ("r1", "S09", "not_applicable"),  # mismatch: detector has verdict
            ("r1", "S02", "present"),  # mismatch: detector null for binary label
        ]
    )

    result = compute_agreement(labels, runs)
    assert result is not None
    assert result["judgments"] == 1
    assert result["applicability_mismatches"] == 2
    assert result["not_applicable_pairs"] == 2

# Labels referencing runs absent from the dataset yield None (no fabricated
# agreement) and are reported as missing.
def test_all_labeled_runs_missing_returns_none():
    runs = make_runs_df([{"run_id": "other", "S01": True}])
    labels = make_labels([("ghost", "S01", "present")])
    assert compute_agreement(labels, runs) is None

# Macro rendering for the no-labels case stays n/a.
def test_audit_macros_none():
    macros = audit_macros(None)
    assert macros["AuditAgreementPct"] == "n/a"
    assert macros["AuditJudgments"] == "n/a"

# The LaTeX table renders per-smell rows and a total line.
def test_render_agreement_table_contains_rows():
    runs = make_runs_df([{"run_id": "r1", "S01": True, "S02": False}])
    labels = make_labels([("r1", "S01", "present"), ("r1", "S02", "present")])
    result = compute_agreement(labels, runs)
    assert result is not None

    table = render_agreement_table(result)
    assert "S01 & 1 & 1 & 0" in table
    assert "S02 & 1 & 0 & 1" in table
    assert "\\textbf{Total} & 2 & 1 & 1" in table
