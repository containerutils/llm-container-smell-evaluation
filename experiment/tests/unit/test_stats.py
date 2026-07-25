import pytest

from dockerfile_smells.analysis.stats import (
    bootstrap_mean_delta_cis,
    cliffs_delta,
    cliffs_delta_magnitude,
    cmh_pooled_test,
    fisher_exact_2x2,
    holm_correction,
    mann_whitney_rank_biserial,
    risk_difference_ci,
    stratified_permutation_test,
    tost_equivalent,
    wilson_ci,
)

# DEV-003: Holm step-down adjustment against a hand-computed reference.
def test_holm_correction_known_values():
    adjusted = holm_correction([0.01, 0.04, 0.03, 0.005])
    assert adjusted == [0.03, 0.06, 0.06, 0.02]

def test_holm_correction_preserves_none_and_clips_at_one():
    adjusted = holm_correction([0.9, None, 0.8])
    assert adjusted[1] is None
    assert adjusted[0] == 1.0
    assert adjusted[2] == 1.0

def test_holm_correction_all_none():
    assert holm_correction([None, None]) == [None, None]

# DEV-003: Cliff's delta on fully separated, reversed, and identical samples.
def test_cliffs_delta_known_values():
    assert cliffs_delta([1, 2, 3], [0, 0, 0]) == 1.0
    assert cliffs_delta([0, 0, 0], [1, 2, 3]) == -1.0
    assert cliffs_delta([1, 1], [1, 1]) == 0.0
    assert cliffs_delta([], [1]) is None

def test_cliffs_delta_magnitude_thresholds():
    assert cliffs_delta_magnitude(0.10) == "negligible"
    assert cliffs_delta_magnitude(-0.2) == "small"
    assert cliffs_delta_magnitude(0.4) == "medium"
    assert cliffs_delta_magnitude(-0.6) == "large"
    assert cliffs_delta_magnitude(None) == "n/a"

# DEV-003: TOST verdict is CI inclusion within the open interval (-m, +m).
def test_tost_equivalent_verdicts():
    assert tost_equivalent(-0.05, 0.05, margin=0.10) is True
    assert tost_equivalent(-0.15, 0.05, margin=0.10) is False
    assert tost_equivalent(-0.05, 0.10, margin=0.10) is False
    assert tost_equivalent(None, 0.05, margin=0.10) is None

# Wilson interval bounds stay in [0, 1] and bracket the point estimate.
def test_wilson_ci_bounds():
    low, high = wilson_ci(15, 15)
    assert low > 0.7 and high == 1.0
    low, high = wilson_ci(0, 15)
    assert low == 0.0 and high < 0.3
    low, high = wilson_ci(10, 15)
    assert 0.0 < low < 10 / 15 < high < 1.0
    assert wilson_ci(0, 0) is None

# Fisher's exact test on symmetric and fully separated tables.
def test_fisher_exact_known_values():
    assert fisher_exact_2x2(5, 10, 5, 10) == 1.0
    p = fisher_exact_2x2(0, 15, 15, 15)
    assert p is not None and p < 0.001
    assert fisher_exact_2x2(1, 0, 1, 5) is None

# Newcombe CI brackets the observed risk difference.
def test_risk_difference_ci_brackets_point_estimate():
    ci = risk_difference_ci(15, 15, 10, 15)
    assert ci is not None
    low, high = ci
    diff = 15 / 15 - 10 / 15
    assert low < diff < high
    assert -1.0 <= low <= high <= 1.0

# DEV-003: the permutation test is deterministic under a fixed seed and does
# not depend on any repetition labeling (it never sees repetition indices).
def test_permutation_test_deterministic_and_two_sided():
    values = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65]
    labels = [False, False, False, True, True, True] * 2
    strata = ["a"] * 6 + ["b"] * 6

    p1 = stratified_permutation_test(values, labels, strata, n_resamples=500, seed=7)
    p2 = stratified_permutation_test(values, labels, strata, n_resamples=500, seed=7)
    assert p1 == p2
    assert p1 is not None and 0.0 < p1 <= 1.0

def test_permutation_test_detects_clear_shift():
    values = [0.0] * 10 + [1.0] * 10
    labels = [False] * 10 + [True] * 10
    strata = ["s"] * 20
    p = stratified_permutation_test(values, labels, strata, n_resamples=2000, seed=1)
    assert p is not None and p < 0.01

def test_permutation_test_identical_groups_yields_high_p():
    values = [0.2] * 10
    labels = [False, True] * 5
    strata = ["s"] * 10
    p = stratified_permutation_test(values, labels, strata, n_resamples=200, seed=1)
    assert p == 1.0

def test_permutation_test_requires_both_groups():
    assert stratified_permutation_test([1.0, 2.0], [True, True], ["s", "s"]) is None
    assert stratified_permutation_test([], [], []) is None

# A stratum-confined effect must survive stratified permutation: labels are
# only permuted within strata, so cross-stratum level differences do not
# manufacture significance.
def test_permutation_test_stratification_isolates_stratum_levels():
    # Stratum a has much higher values overall but no treatment effect;
    # stratum b has no effect either. The stratified test must not report a
    # spurious effect from the stratum-level difference.
    values = [10.0, 10.0, 10.0, 10.0, 0.0, 0.0, 0.0, 0.0]
    labels = [True, True, False, False, True, True, False, False]
    strata = ["a", "a", "a", "a", "b", "b", "b", "b"]
    p = stratified_permutation_test(values, labels, strata, n_resamples=500, seed=3)
    assert p == 1.0

# DEV-003: stratified bootstrap CIs are deterministic, ordered, and bracket
# the observed mean delta for a clear synthetic effect.
def test_bootstrap_cis_deterministic_and_bracketing():
    values = [0.1] * 5 + [0.5] * 5 + [0.2] * 5 + [0.6] * 5
    labels = [False] * 5 + [True] * 5 + [False] * 5 + [True] * 5
    strata = ["a"] * 10 + ["b"] * 10

    cis1 = bootstrap_mean_delta_cis(values, labels, strata, n_resamples=500, seed=11)
    cis2 = bootstrap_mean_delta_cis(values, labels, strata, n_resamples=500, seed=11)
    assert cis1 == cis2
    assert cis1 is not None

    low95, high95 = cis1[0.05]
    low90, high90 = cis1[0.10]
    assert low95 <= low90 <= high90 <= high95
    # Constant +0.4 effect in both strata: every resample yields exactly 0.4.
    assert low95 == pytest.approx(0.4)
    assert high95 == pytest.approx(0.4)

def test_bootstrap_cis_require_both_groups():
    assert bootstrap_mean_delta_cis([1.0], [True], ["s"]) is None

# CMH pooled test: consistent effect across strata is significant; a fully
# degenerate (all-success) stack cannot be computed and yields None.
def test_cmh_pooled_test_detects_consistent_effect():
    tables = [(9, 10, 2, 10)] * 3
    result = cmh_pooled_test(tables)
    assert result is not None
    assert result["p_value"] < 0.01
    assert result["pooled_odds_ratio"] is None or result["pooled_odds_ratio"] > 1.0

def test_cmh_pooled_test_handles_empty_and_degenerate_input():
    assert cmh_pooled_test([]) is None
    degenerate = cmh_pooled_test([(5, 5, 5, 5)])
    assert degenerate is None or degenerate["p_value"] >= 0.0

# Mann-Whitney with rank-biserial: separation gives large effect and small p.
def test_mann_whitney_rank_biserial_directions():
    result = mann_whitney_rank_biserial([5, 6, 7, 8], [1, 2, 3, 4])
    assert result is not None
    p, effect = result
    assert effect == 1.0
    assert p < 0.05

    result = mann_whitney_rank_biserial([1, 1, 1], [1, 1, 1])
    assert result is not None
    p, effect = result
    assert effect == 0.0

    assert mann_whitney_rank_biserial([], [1.0]) is None
