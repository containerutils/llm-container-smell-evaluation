import polars as pl
import pytest

from dockerfile_smells.analysis.analyse import (
    compute_rq1_context_stats,
    compute_rq2_functional_stats,
    compute_summary_macros,
    format_ci,
    format_p_value,
)
from dockerfile_smells.analysis.outcomes import is_build_success

# Regression (B04): build success means an image was built. EXTRACTION_FAILURE
# and MISSING rows must never count as build successes.
def test_build_success_definition():
    assert is_build_success("FUNCTIONAL_SUCCESS")
    assert is_build_success("RPC_FAILURE")
    assert is_build_success("STARTUP_FAILURE")
    assert is_build_success("STARTUP_TIMEOUT")
    assert not is_build_success("BUILD_FAILURE")
    assert not is_build_success("EXTRACTION_FAILURE")
    assert not is_build_success("MISSING")

# Regression (B04): human baseline rows must not enter the LLM-population
# macros, and unmeasured prevalences must not be averaged as 0.0.
def test_macros_exclude_baselines_and_unmeasured_rows():
    df = pl.DataFrame({
        "model_code": ["m1", "m1", "baseline"],
        "condition": ["metadata-only", "repository-aware", "baseline"],
        "functional_outcome": ["EXTRACTION_FAILURE", "FUNCTIONAL_SUCCESS", "FUNCTIONAL_SUCCESS"],
        "smell_prevalence": [None, 0.2, 0.0],
    })

    macros = compute_summary_macros(df)

    assert macros["total_runs"] == 2, "baseline rows must be excluded"
    assert macros["build_success_pct"] == 50.0, "extraction failure is not a build success"
    assert macros["func_success_pct"] == 50.0
    assert macros["avg_prevalence"] == 0.2, "unmeasured rows must not be averaged as 0.0"

def _llm_df(rows):
    return pl.DataFrame(
        {
            "model_code": [r[0] for r in rows],
            "service": [r[1] for r in rows],
            "condition": [r[2] for r in rows],
            "smell_prevalence": [r[3] for r in rows],
            "functional_outcome": [r[4] for r in rows],
            "hadolint_total_findings": [r[5] for r in rows],
        }
    )

# DEV-003: RQ1 context statistics exclude null prevalences, never pair by
# repetition index (no repetition column is consumed at all), and report
# means, deltas, permutation p, CIs, and equivalence verdicts per provider.
def test_rq1_context_stats_ignores_nulls_and_reports_delta():
    rows = []
    for service in ["ad", "payment"]:
        for i in range(4):
            rows.append(("m1", service, "metadata-only", 0.2, "FUNCTIONAL_SUCCESS", 1))
            rows.append(("m1", service, "repository-aware", 0.2, "FUNCTIONAL_SUCCESS", 1))
    rows.append(("m1", "ad", "metadata-only", None, "BUILD_FAILURE", None))

    stats_rows = compute_rq1_context_stats(_llm_df(rows))
    m1 = stats_rows[0]
    assert m1["model_code"] == "m1"
    assert m1["mean_meta"] == pytest.approx(0.2)
    assert m1["mean_repo"] == pytest.approx(0.2)
    assert m1["delta"] == pytest.approx(0.0)
    assert m1["p_perm"] == 1.0
    assert m1["equivalent"] is True
    # Providers without data yield n/a-style None values, never crashes.
    m2 = stats_rows[1]
    assert m2["p_perm"] is None and m2["equivalent"] is None

# DEV-003: RQ2 functional statistics compute counts, Fisher p-values, and
# Holm adjustments per provider from raw outcome rows.
def test_rq2_functional_stats_counts_and_tests():
    rows = []
    for _ in range(5):
        rows.append(("m1", "ad", "metadata-only", 0.1, "BUILD_FAILURE", 0))
        rows.append(("m1", "ad", "repository-aware", 0.1, "FUNCTIONAL_SUCCESS", 0))

    stats_rows = compute_rq2_functional_stats(_llm_df(rows))
    m1 = stats_rows[0]
    assert (m1["k_meta"], m1["n_meta"], m1["k_repo"], m1["n_repo"]) == (0, 5, 5, 5)
    assert m1["risk_difference"] == 1.0
    assert m1["p_fisher"] is not None and m1["p_fisher"] < 0.05
    assert m1["p_holm"] is not None and m1["p_holm"] >= m1["p_fisher"]

def test_formatting_helpers():
    assert format_p_value(None) == "n/a"
    assert format_p_value(0.0004) == "<0.001"
    assert format_p_value(0.042) == "0.042"
    assert format_ci(None) == "n/a"
    assert format_ci((-0.031, 0.045)) == "[-0.03, +0.04]"
    assert format_ci((0.42, 0.85), "{:.2f}") == "[0.42, 0.85]"
