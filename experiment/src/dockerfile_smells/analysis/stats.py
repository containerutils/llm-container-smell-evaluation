"""Statistical primitives for the study's analysis phase (DEV-003).

All resampling procedures are deterministic: they take an explicit seed
(default DEFAULT_SEED) and a fixed resample count (default DEFAULT_RESAMPLES).
Functions return None when a statistic cannot be computed from the provided
data - callers render such values as "n/a" instead of substituting a
different test.

Methodological notes:
- The stratified permutation test replaces the previous paired Wilcoxon
  signed-rank test. Repetition indices are arbitrary labels of independent
  draws, so pairing by (service, repetition) was artificial; permuting
  condition labels within service strata is invariant to repetition labeling
  and respects the design's only true stratum (service).
- Equivalence (TOST) uses the confidence-interval inclusion formulation:
  equivalence at level alpha holds iff the (1 - 2*alpha) CI of the effect
  lies entirely within (-margin, +margin).
"""

import numpy as np
import scipy.stats as sps  # type: ignore

DEFAULT_SEED = 20260724
DEFAULT_RESAMPLES = 10_000
EQUIVALENCE_MARGIN_ASP = 0.10

# Romano et al. thresholds for interpreting Cliff's delta magnitudes.
CLIFFS_DELTA_THRESHOLDS = (
    (0.147, "negligible"),
    (0.33, "small"),
    (0.474, "medium"),
)


def _split_groups(values, is_treatment):
    values = np.asarray(values, dtype=float)
    mask = np.asarray(is_treatment, dtype=bool)
    return values[mask], values[~mask]


def stratified_permutation_test(
    values,
    is_treatment,
    strata,
    n_resamples=DEFAULT_RESAMPLES,
    seed=DEFAULT_SEED,
):
    """Two-sided stratified permutation test for a difference in means.

    The statistic is mean(treatment) - mean(control) over all observations.
    For each permutation, treatment labels are shuffled independently within
    each stratum, preserving per-stratum group sizes. Returns the two-sided
    p-value, or None when either group is empty.
    """
    values = np.asarray(values, dtype=float)
    labels = np.asarray(is_treatment, dtype=bool)
    strata = np.asarray(strata)

    if len(values) == 0 or len(values) != len(labels) or len(values) != len(strata):
        return None
    if labels.all() or (~labels).all():
        return None

    treat, ctrl = _split_groups(values, labels)
    observed = treat.mean() - ctrl.mean()

    rng = np.random.default_rng(seed)
    stratum_indices = [np.where(strata == s)[0] for s in np.unique(strata)]

    exceed = 0
    perm_labels = labels.copy()
    for _ in range(n_resamples):
        for idx in stratum_indices:
            perm_labels[idx] = rng.permutation(perm_labels[idx])
        p_treat = values[perm_labels].mean()
        p_ctrl = values[~perm_labels].mean()
        if abs(p_treat - p_ctrl) >= abs(observed) - 1e-12:
            exceed += 1

    return (1 + exceed) / (1 + n_resamples)


def bootstrap_mean_delta_cis(
    values,
    is_treatment,
    strata,
    alphas=(0.05, 0.10),
    n_resamples=DEFAULT_RESAMPLES,
    seed=DEFAULT_SEED,
):
    """Stratified bootstrap percentile CIs for mean(treatment) - mean(control).

    Observations are resampled with replacement within each
    (stratum, treatment) cell, preserving cell sizes. Returns a dict mapping
    each alpha to its (low, high) percentile interval, or None when either
    group is empty.
    """
    values = np.asarray(values, dtype=float)
    labels = np.asarray(is_treatment, dtype=bool)
    strata = np.asarray(strata)

    if len(values) == 0 or labels.all() or (~labels).all():
        return None

    cells = []
    for s in np.unique(strata):
        for t in (True, False):
            idx = np.where((strata == s) & (labels == t))[0]
            if len(idx) > 0:
                cells.append((idx, t))

    rng = np.random.default_rng(seed)
    deltas = np.empty(n_resamples)
    for i in range(n_resamples):
        treat_sum = treat_n = ctrl_sum = ctrl_n = 0.0
        for idx, is_treat in cells:
            draw = values[idx[rng.integers(0, len(idx), size=len(idx))]]
            if is_treat:
                treat_sum += draw.sum()
                treat_n += len(draw)
            else:
                ctrl_sum += draw.sum()
                ctrl_n += len(draw)
        deltas[i] = treat_sum / treat_n - ctrl_sum / ctrl_n

    result = {}
    for alpha in alphas:
        low = float(np.quantile(deltas, alpha / 2))
        high = float(np.quantile(deltas, 1 - alpha / 2))
        result[alpha] = (low, high)
    return result


def cliffs_delta(treatment, control):
    """Cliff's delta: P(treatment > control) - P(treatment < control).

    Equals the rank-biserial correlation. Positive values mean the treatment
    group is stochastically larger. Returns None for empty inputs.
    """
    x = np.asarray(treatment, dtype=float)
    y = np.asarray(control, dtype=float)
    if len(x) == 0 or len(y) == 0:
        return None
    greater = 0
    less = 0
    for xi in x:
        greater += int(np.sum(xi > y))
        less += int(np.sum(xi < y))
    return (greater - less) / (len(x) * len(y))


def cliffs_delta_magnitude(delta):
    """Interpret a Cliff's delta value per Romano et al. thresholds."""
    if delta is None:
        return "n/a"
    magnitude = "large"
    for threshold, name in CLIFFS_DELTA_THRESHOLDS:
        if abs(delta) < threshold:
            magnitude = name
            break
    return magnitude


def tost_equivalent(ci_low, ci_high, margin=EQUIVALENCE_MARGIN_ASP):
    """CI-inclusion TOST verdict: CI strictly inside (-margin, +margin)."""
    if ci_low is None or ci_high is None:
        return None
    return bool(-margin < ci_low and ci_high < margin)


def wilson_ci(successes, total, alpha=0.05):
    """Wilson score interval for a binomial proportion."""
    if total <= 0:
        return None
    from statsmodels.stats.proportion import proportion_confint  # type: ignore

    low, high = proportion_confint(successes, total, alpha=alpha, method="wilson")
    return float(low), float(high)


def fisher_exact_2x2(successes_a, total_a, successes_b, total_b):
    """Two-sided Fisher's exact test on a 2x2 success/failure table."""
    if total_a <= 0 or total_b <= 0:
        return None
    table = [
        [successes_a, total_a - successes_a],
        [successes_b, total_b - successes_b],
    ]
    _, p_value = sps.fisher_exact(table, alternative="two-sided")
    return float(p_value)


def risk_difference_ci(successes_treat, total_treat, successes_ctrl, total_ctrl, alpha=0.05):
    """Newcombe score CI for p_treatment - p_control."""
    if total_treat <= 0 or total_ctrl <= 0:
        return None
    from statsmodels.stats.proportion import confint_proportions_2indep  # type: ignore

    low, high = confint_proportions_2indep(
        successes_treat,
        total_treat,
        successes_ctrl,
        total_ctrl,
        method="newcomb",
        compare="diff",
        alpha=alpha,
    )
    return float(low), float(high)


def holm_correction(p_values):
    """Holm-Bonferroni step-down adjustment.

    Accepts a sequence that may contain None entries; None values are ignored
    for the correction and returned unchanged in their positions.
    """
    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None]
    adjusted = [None] * len(p_values)
    if not indexed:
        return adjusted

    m = len(indexed)
    indexed.sort(key=lambda item: item[1])
    running_max = 0.0
    for rank, (original_index, p) in enumerate(indexed):
        value = (m - rank) * p
        running_max = max(running_max, value)
        adjusted[original_index] = min(1.0, running_max)
    return adjusted


def cmh_pooled_test(tables):
    """Cochran-Mantel-Haenszel test over stratified 2x2 tables.

    Each table is (successes_treat, total_treat, successes_ctrl, total_ctrl).
    Returns {"pooled_odds_ratio": float | None, "p_value": float} or None
    when the test cannot be computed.
    """
    from statsmodels.stats.contingency_tables import StratifiedTable  # type: ignore

    arrays = []
    for successes_treat, total_treat, successes_ctrl, total_ctrl in tables:
        arrays.append(np.array([
            [successes_treat, total_treat - successes_treat],
            [successes_ctrl, total_ctrl - successes_ctrl],
        ]))
    if not arrays:
        return None

    try:
        stratified = StratifiedTable(arrays)
        test = stratified.test_null_odds(correction=True)
        p_value = float(test.pvalue)
        pooled_or = float(stratified.oddsratio_pooled)
        if np.isnan(p_value):
            return None
        if np.isnan(pooled_or) or np.isinf(pooled_or):
            pooled_or = None
        return {"pooled_odds_ratio": pooled_or, "p_value": p_value}
    except Exception:
        return None


def mann_whitney_rank_biserial(group_a, group_b):
    """Two-sided Mann-Whitney U test with rank-biserial effect size.

    The rank-biserial correlation is computed exactly as Cliff's delta of
    group_a versus group_b (positive values: group_a stochastically larger).
    Returns (p_value, rank_biserial) or None when the test cannot run.
    """
    x = np.asarray(group_a, dtype=float)
    y = np.asarray(group_b, dtype=float)
    if len(x) == 0 or len(y) == 0:
        return None
    try:
        _, p_value = sps.mannwhitneyu(x, y, alternative="two-sided")
    except ValueError:
        return None
    effect = cliffs_delta(x, y)
    if effect is None:
        return None
    return float(p_value), float(effect)
