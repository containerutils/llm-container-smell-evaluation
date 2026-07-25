import sys
import polars as pl
from pathlib import Path

# Add src folder to PYTHONPATH dynamically before local imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.analysis.outcomes import BUILD_SUCCESS_OUTCOMES
from dockerfile_smells.analysis import stats
from dockerfile_smells.analysis.audit_agreement import (
    audit_macros,
    compute_agreement,
    load_audit_labels,
    render_agreement_table,
)

model_names_map = {
    "m1": "GPT-5.5",
    "m2": "Claude Sonnet 5",
    "m3": "Gemini 3.6 Flash",
    "m4": "Kimi K3"
}

MODEL_CODES = ["m1", "m2", "m3", "m4"]
META_CONDITION = "metadata-only"
REPO_CONDITION = "repository-aware"

def format_p_value(p_val):
    if p_val is None:
        return "n/a"
    if p_val < 0.001:
        return "<0.001"
    return f"{p_val:.3f}"

def format_stat(value, fmt="{:.2f}"):
    return fmt.format(value) if value is not None else "n/a"

def format_ci(ci, fmt="{:+.2f}"):
    if ci is None:
        return "n/a"
    return f"[{fmt.format(ci[0])}, {fmt.format(ci[1])}]"

def compute_rq1_context_stats(llm_df):
    """
    Per-provider context effect on smell prevalence (DEV-003).

    The previous paired Wilcoxon test paired independent repetitions by their
    arbitrary (service, repetition) index; it is replaced by a stratified
    permutation test (condition labels permuted within service strata), a
    stratified bootstrap CI for the mean delta, Cliff's delta, a TOST-style
    equivalence verdict (90% CI within +/- 0.10 ASP), and Holm correction
    across the four provider-level tests.
    """
    results = []
    for m in MODEL_CODES:
        rows = llm_df.filter(
            (pl.col("model_code") == m) & pl.col("smell_prevalence").is_not_null()
        )
        meta_rows = rows.filter(pl.col("condition") == META_CONDITION)
        repo_rows = rows.filter(pl.col("condition") == REPO_CONDITION)

        values = rows["smell_prevalence"].to_list()
        is_repo = (rows["condition"] == REPO_CONDITION).to_list()
        strata = rows["service"].to_list()

        mean_meta = meta_rows["smell_prevalence"].mean()
        mean_repo = repo_rows["smell_prevalence"].mean()
        delta = None
        if mean_meta is not None and mean_repo is not None:
            delta = mean_repo - mean_meta

        p_perm = stats.stratified_permutation_test(values, is_repo, strata)
        cis = stats.bootstrap_mean_delta_cis(values, is_repo, strata, alphas=(0.05, 0.10))
        ci95 = cis[0.05] if cis else None
        ci90 = cis[0.10] if cis else None
        cliff = stats.cliffs_delta(
            repo_rows["smell_prevalence"].to_list(),
            meta_rows["smell_prevalence"].to_list(),
        )
        equivalent = stats.tost_equivalent(ci90[0], ci90[1]) if ci90 else None

        results.append({
            "model_code": m,
            "mean_meta": mean_meta,
            "mean_repo": mean_repo,
            "delta": delta,
            "ci95": ci95,
            "ci90": ci90,
            "p_perm": p_perm,
            "cliffs_delta": cliff,
            "equivalent": equivalent,
        })

    for result, p_holm in zip(results, stats.holm_correction([r["p_perm"] for r in results])):
        result["p_holm"] = p_holm
    return results

def _condition_success_counts(rows, condition):
    subset = rows.filter(pl.col("condition") == condition)
    successes = subset.filter(pl.col("functional_outcome") == "FUNCTIONAL_SUCCESS").height
    return successes, subset.height

def compute_rq2_functional_stats(llm_df):
    """
    Per-provider context effect on functional gRPC success (DEV-003):
    Fisher's exact test, Wilson CIs, Newcombe risk-difference CI, and Holm
    correction across the four provider-level tests.
    """
    results = []
    for m in MODEL_CODES:
        rows = llm_df.filter(pl.col("model_code") == m)
        k_meta, n_meta = _condition_success_counts(rows, META_CONDITION)
        k_repo, n_repo = _condition_success_counts(rows, REPO_CONDITION)

        rd = None
        if n_meta > 0 and n_repo > 0:
            rd = k_repo / n_repo - k_meta / n_meta

        results.append({
            "model_code": m,
            "k_meta": k_meta,
            "n_meta": n_meta,
            "k_repo": k_repo,
            "n_repo": n_repo,
            "wilson_meta": stats.wilson_ci(k_meta, n_meta),
            "wilson_repo": stats.wilson_ci(k_repo, n_repo),
            "risk_difference": rd,
            "rd_ci": stats.risk_difference_ci(k_repo, n_repo, k_meta, n_meta),
            "p_fisher": stats.fisher_exact_2x2(k_meta, n_meta, k_repo, n_repo),
        })

    for result, p_holm in zip(results, stats.holm_correction([r["p_fisher"] for r in results])):
        result["p_holm"] = p_holm
    return results

def compute_rq2_pooled_stats(llm_df):
    """
    Pooled context effect on functional success via a Cochran-Mantel-Haenszel
    test over 2x2 tables stratified by (provider, service).
    """
    tables = []
    for m in MODEL_CODES:
        for service in sorted(llm_df["service"].unique().to_list()):
            cell = llm_df.filter(
                (pl.col("model_code") == m) & (pl.col("service") == service)
            )
            k_meta, n_meta = _condition_success_counts(cell, META_CONDITION)
            k_repo, n_repo = _condition_success_counts(cell, REPO_CONDITION)
            if n_meta > 0 and n_repo > 0:
                tables.append((k_repo, n_repo, k_meta, n_meta))

    k_meta_total, n_meta_total = _condition_success_counts(llm_df, META_CONDITION)
    k_repo_total, n_repo_total = _condition_success_counts(llm_df, REPO_CONDITION)

    return {
        "cmh": stats.cmh_pooled_test(tables),
        "k_meta_total": k_meta_total,
        "n_meta_total": n_meta_total,
        "k_repo_total": k_repo_total,
        "n_repo_total": n_repo_total,
    }

def compute_relationship_stats(llm_df):
    """
    RQ2 relationship between static quality signals and functional success:
    Mann-Whitney U tests with rank-biserial effect sizes comparing ASP and
    Hadolint finding counts between functional successes and non-successes.
    """
    def mw_for(column):
        rows = llm_df.filter(pl.col(column).is_not_null())
        success = rows.filter(pl.col("functional_outcome") == "FUNCTIONAL_SUCCESS")
        failure = rows.filter(pl.col("functional_outcome") != "FUNCTIONAL_SUCCESS")
        return stats.mann_whitney_rank_biserial(
            success[column].to_list(), failure[column].to_list()
        )

    return {
        "asp": mw_for("smell_prevalence"),
        "hadolint": mw_for("hadolint_total_findings"),
    }

def compute_summary_macros(df):
    """
    Computes the LLM-population summary macros. Human baseline rows are
    excluded: the macros describe generated Dockerfiles only. Build success
    is defined positively (an image was built), so EXTRACTION_FAILURE, API
    failures, and MISSING rows are never counted as build successes. Rows
    without a measured smell prevalence do not contribute to means.
    """
    llm_df = df.filter(pl.col("model_code") != "baseline")
    total_runs = llm_df.height
    
    build_success_count = llm_df.filter(
        pl.col("functional_outcome").is_in(list(BUILD_SUCCESS_OUTCOMES))
    ).height
    build_success_pct = (build_success_count / total_runs) * 100 if total_runs > 0 else 0.0
    
    func_success_count = llm_df.filter(pl.col("functional_outcome") == "FUNCTIONAL_SUCCESS").height
    func_success_pct = (func_success_count / total_runs) * 100 if total_runs > 0 else 0.0
    
    avg_prevalence = llm_df["smell_prevalence"].mean()
    avg_prevalence = float(avg_prevalence) if avg_prevalence is not None else 0.0
    
    meta_mean = llm_df.filter(pl.col("condition") == "metadata-only")["smell_prevalence"].mean() or 0.0
    repo_mean = llm_df.filter(pl.col("condition") == "repository-aware")["smell_prevalence"].mean() or 0.0
    
    return {
        "total_runs": total_runs,
        "build_success_pct": build_success_pct,
        "func_success_pct": func_success_pct,
        "avg_prevalence": avg_prevalence,
        "mean_delta": repo_mean - meta_mean,
    }

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_analysis():
    print("==================================================")
    print("      Dockerfile Study - Analysis Phase          ")
    print("==================================================")
    
    root = get_repo_root()
    parquet_path = root / "experiment/results/derived/runs.parquet"
    latex_dir = root / "latex/generated"
    tables_dir = latex_dir / "tables"
    
    tables_dir.mkdir(parents=True, exist_ok=True)
    
    if not parquet_path.exists():
        print(f"[FAILURE] Parquet dataset missing at {parquet_path}. Run aggregate first!")
        sys.exit(1)
        
    df = pl.read_parquet(parquet_path)
    print(f"[PROGRESS] Loaded master dataset runs.parquet (rows: {df.height})", flush=True)
    
    # LLM population only: human baselines are reference points, not part of
    # the generated-Dockerfile population the macros and tables describe
    llm_df = df.filter(pl.col("model_code") != "baseline")
    
    # 1. Calculate general summaries and inferential statistics (DEV-003)
    macros = compute_summary_macros(df)
    rq1_stats = compute_rq1_context_stats(llm_df)
    rq2_stats = compute_rq2_functional_stats(llm_df)
    rq2_pooled = compute_rq2_pooled_stats(llm_df)
    relationship = compute_relationship_stats(llm_df)

    labels_path = root / "experiment/results/audit/audit-labels.csv"
    audit_labels = load_audit_labels(labels_path)
    agreement = compute_agreement(audit_labels, df) if audit_labels is not None else None
    if audit_labels is None:
        print(f"[PROGRESS] No audit labels found at {labels_path}; audit macros render n/a")
    
    # Write results-macros.tex
    equivalent_count = sum(1 for r in rq1_stats if r["equivalent"] is True)
    cmh = rq2_pooled["cmh"]
    pooled_meta_pct = 100.0 * rq2_pooled["k_meta_total"] / rq2_pooled["n_meta_total"]
    pooled_repo_pct = 100.0 * rq2_pooled["k_repo_total"] / rq2_pooled["n_repo_total"]
    macro_values = {
        "TotalGeneratedDockerfiles": str(macros["total_runs"]),
        "OverallBuildSuccess": f"{macros['build_success_pct']:.1f}\\%",
        "OverallFunctionalSuccess": f"{macros['func_success_pct']:.1f}\\%",
        "OverallAveragePrevalence": f"{macros['avg_prevalence']:.2f}",
        "MeanContextSmellEffect": f"{macros['mean_delta']:.2f}",
        "EquivalenceMarginASP": f"{stats.EQUIVALENCE_MARGIN_ASP:.2f}",
        "ContextEquivalentProviderCount": str(equivalent_count),
        "PooledFunctionalMeta": f"{rq2_pooled['k_meta_total']}/{rq2_pooled['n_meta_total']}",
        "PooledFunctionalRepo": f"{rq2_pooled['k_repo_total']}/{rq2_pooled['n_repo_total']}",
        "PooledFunctionalMetaPct": f"{pooled_meta_pct:.1f}\\%",
        "PooledFunctionalRepoPct": f"{pooled_repo_pct:.1f}\\%",
        "CMHPValue": format_p_value(cmh["p_value"]) if cmh else "n/a",
        "CMHCommonOddsRatio": format_stat(cmh["pooled_odds_ratio"]) if cmh else "n/a",
        "ASPFunctionalMWP": format_p_value(relationship["asp"][0]) if relationship["asp"] else "n/a",
        "ASPFunctionalRankBiserial": format_stat(relationship["asp"][1], "{:+.2f}") if relationship["asp"] else "n/a",
        "HadolintFunctionalMWP": format_p_value(relationship["hadolint"][0]) if relationship["hadolint"] else "n/a",
        "HadolintFunctionalRankBiserial": format_stat(relationship["hadolint"][1], "{:+.2f}") if relationship["hadolint"] else "n/a",
    }
    macro_values.update(audit_macros(agreement))

    macros_path = latex_dir / "results-macros.tex"
    with open(macros_path, "w", encoding="utf-8") as f:
        f.write("% AUTO-GENERATED - DO NOT EDIT\n")
        f.write(f"% Dataset Row Count (LLM runs, excluding baselines): {macros['total_runs']}\n")
        f.write("% Inferential statistics per DEV-003 (seed 20260724, 10000 resamples)\n")
        for name, value in macro_values.items():
            f.write(f"\\newcommand{{\\{name}}}{{{value}}}\n")
    print(f"[SUCCESS] Wrote LaTeX results macros to {macros_path}")
    
    # 2. Table 1: Smell Prevalence LaTeX Table
    # Group by model_code and condition, getting average smell prevalence
    prev_summary = (
        llm_df.group_by(["model_code", "condition"])
        .agg(
            pl.col("smell_prevalence").mean().alias("mean_prev"),
            pl.col("smell_prevalence").max().alias("max_prev")
        )
        .sort(["model_code", "condition"])
    )
    
    t1_lines = [
        "\\begin{tabular}{llcc}",
        "\\toprule",
        "\\textbf{Model Name} & \\textbf{Information Condition} & \\textbf{Mean Prevalence} & \\textbf{Max Prevalence} \\\\",
        "\\midrule"
    ]
    for row in prev_summary.iter_rows():
        m_code, cond, mean_p, max_p = row
        m_name = model_names_map.get(m_code.lower(), m_code.upper())
        t1_lines.append(f"{m_name} & {cond} & {format_stat(mean_p)} & {format_stat(max_p)} \\\\")
    t1_lines.append("\\bottomrule")
    t1_lines.append("\\end{tabular}")
    
    t1_path = tables_dir / "smell-prevalence.tex"
    with open(t1_path, "w", encoding="utf-8") as f:
        f.write("\n".join(t1_lines))
    print(f" - [SUCCESS] Wrote Smell Prevalence LaTeX Table to {t1_path}")
    
    # 3. Table 2: Functional Outcomes LaTeX Table (counts with Wilson 95% CIs)
    t2_lines = [
        "\\begin{tabular}{llccc}",
        "\\toprule",
        "\\textbf{Model Name} & \\textbf{Information Condition} & \\textbf{Successes} & \\textbf{Total Runs} & \\textbf{Rate [95\\% CI]} \\\\",
        "\\midrule"
    ]
    for r in rq2_stats:
        m_name = model_names_map[r["model_code"]]
        for cond, k, n, wilson in [
            (META_CONDITION, r["k_meta"], r["n_meta"], r["wilson_meta"]),
            (REPO_CONDITION, r["k_repo"], r["n_repo"], r["wilson_repo"]),
        ]:
            rate = format_stat(k / n if n > 0 else None)
            ci = format_ci(wilson, "{:.2f}")
            t2_lines.append(f"{m_name} & {cond} & {k} & {n} & {rate} {ci} \\\\")
    t2_lines.append("\\bottomrule")
    t2_lines.append("\\end{tabular}")
    
    t2_path = tables_dir / "functional-outcomes.tex"
    with open(t2_path, "w", encoding="utf-8") as f:
        f.write("\n".join(t2_lines))
    print(f" - [SUCCESS] Wrote Functional Outcomes LaTeX Table to {t2_path}")
    
    # 4. Table 3: RQ1 Context Effects (stratified permutation test, bootstrap
    # CIs, Cliff's delta, Holm adjustment, and TOST equivalence per DEV-003)
    t3_lines = [
        "\\begin{tabular}{lccccccc}",
        "\\toprule",
        "\\textbf{Model Name} & \\textbf{Mean (Meta)} & \\textbf{Mean (Repo)} & \\textbf{$\\Delta$ [95\\% CI]} & \\textbf{p (perm.)} & \\textbf{p (Holm)} & \\textbf{Cliff's $\\delta$} & \\textbf{Equiv.\\ ($\\pm$0.10)} \\\\",
        "\\midrule"
    ]
    for r in rq1_stats:
        m_name = model_names_map[r["model_code"]]
        delta_str = format_stat(r["delta"], "{:+.2f}")
        ci_str = format_ci(r["ci95"])
        cliff_str = format_stat(r["cliffs_delta"], "{:+.2f}")
        if r["equivalent"] is None:
            equiv_str = "n/a"
        else:
            equiv_str = "yes" if r["equivalent"] else "no"
        t3_lines.append(
            f"{m_name} & {format_stat(r['mean_meta'])} & {format_stat(r['mean_repo'])}"
            f" & {delta_str} {ci_str} & {format_p_value(r['p_perm'])}"
            f" & {format_p_value(r['p_holm'])} & {cliff_str} & {equiv_str} \\\\"
        )
    t3_lines.append("\\bottomrule")
    t3_lines.append("\\end{tabular}")
    
    t3_path = tables_dir / "context-effects.tex"
    with open(t3_path, "w", encoding="utf-8") as f:
        f.write("\n".join(t3_lines))
    print(f" - [SUCCESS] Wrote Context Effects LaTeX Table to {t3_path}")
    
    # 5. Table 4: RQ2 Functional Context Effects (Fisher's exact tests,
    # Newcombe risk-difference CIs, Holm adjustment per DEV-003)
    t4_lines = [
        "\\begin{tabular}{lccccc}",
        "\\toprule",
        "\\textbf{Model Name} & \\textbf{Meta} & \\textbf{Repo} & \\textbf{$\\Delta$RD [95\\% CI]} & \\textbf{p (Fisher)} & \\textbf{p (Holm)} \\\\",
        "\\midrule"
    ]
    for r in rq2_stats:
        m_name = model_names_map[r["model_code"]]
        rd_str = format_stat(r["risk_difference"], "{:+.2f}")
        rd_ci_str = format_ci(r["rd_ci"])
        t4_lines.append(
            f"{m_name} & {r['k_meta']}/{r['n_meta']} & {r['k_repo']}/{r['n_repo']}"
            f" & {rd_str} {rd_ci_str} & {format_p_value(r['p_fisher'])}"
            f" & {format_p_value(r['p_holm'])} \\\\"
        )
    t4_lines.append("\\bottomrule")
    t4_lines.append("\\end{tabular}")
    
    t4_path = tables_dir / "functional-context-effects.tex"
    with open(t4_path, "w", encoding="utf-8") as f:
        f.write("\n".join(t4_lines))
    print(f" - [SUCCESS] Wrote Functional Context Effects LaTeX Table to {t4_path}")
    
    # 6. Table 5: Detector-vs-manual audit agreement (DEV-003)
    if agreement is not None:
        t5_path = tables_dir / "audit-agreement.tex"
        with open(t5_path, "w", encoding="utf-8") as f:
            f.write(render_agreement_table(agreement))
        print(f" - [SUCCESS] Wrote Audit Agreement LaTeX Table to {t5_path}")
    
    print("\n[SUCCESS] Statistical and paper compilation analysis complete.")

if __name__ == "__main__":
    run_analysis()
