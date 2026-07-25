"""Detector validation over the frozen 10% audit sample (DEV-003).

Compares independent manual labels (experiment/results/audit/audit-labels.csv)
against the rule engine's verdicts stored in the derived dataset
(runs.parquet columns S01-S15).

Label semantics per (run_id, smell_id):
- "present" / "absent": binary manual judgment for an applicable smell.
- "not_applicable": the per-service applicability mask excludes this smell;
  the detector must have recorded null for the pair to be consistent.

Outputs: overall percent agreement and Cohen's kappa over binary judgments,
applicability-consistency counts, and a per-smell agreement breakdown.
"""

import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.smells.detectors import SMELL_IDS

BINARY_LABELS = {"present", "absent"}
VALID_LABELS = BINARY_LABELS | {"not_applicable"}


def load_audit_labels(labels_path):
    """Loads the audit label CSV; returns None when the file does not exist."""
    path = Path(labels_path)
    if not path.exists():
        return None
    labels = pl.read_csv(path)
    required = {"run_id", "smell_id", "label"}
    missing = required - set(labels.columns)
    if missing:
        raise ValueError(f"audit-labels.csv is missing columns: {sorted(missing)}")
    unknown = set(labels["label"].unique().to_list()) - VALID_LABELS
    if unknown:
        raise ValueError(f"audit-labels.csv contains unknown labels: {sorted(unknown)}")
    unknown_smells = set(labels["smell_id"].unique().to_list()) - set(SMELL_IDS)
    if unknown_smells:
        raise ValueError(
            f"audit-labels.csv contains unknown smell IDs: {sorted(unknown_smells)}"
        )
    return labels


def _detector_verdicts_long(runs_df):
    """Melts the per-run S01-S15 columns into (run_id, smell_id, detected)."""
    frames = []
    for smell_id in SMELL_IDS:
        frames.append(
            runs_df.select(
                pl.col("run_id"),
                pl.lit(smell_id).alias("smell_id"),
                pl.col(smell_id).cast(pl.Boolean).alias("detected"),
            )
        )
    return pl.concat(frames)


def compute_agreement(labels_df, runs_df):
    """Computes agreement statistics between manual labels and detector verdicts.

    Returns a dict with overall and per-smell statistics, or None when no
    labeled run is present in the dataset.
    """
    verdicts = _detector_verdicts_long(runs_df)
    joined = labels_df.join(verdicts, on=["run_id", "smell_id"], how="left")

    labeled_runs = set(labels_df["run_id"].unique().to_list())
    dataset_runs = set(runs_df["run_id"].unique().to_list())
    missing_runs = sorted(labeled_runs - dataset_runs)
    if labeled_runs and labeled_runs == set(missing_runs):
        return None

    binary = joined.filter(pl.col("label").is_in(list(BINARY_LABELS)))
    not_applicable = joined.filter(pl.col("label") == "not_applicable")

    # Applicability consistency: manual binary label requires a detector
    # verdict; manual not_applicable requires a null detector verdict.
    applicability_mismatches = (
        binary.filter(pl.col("detected").is_null()).height
        + not_applicable.filter(pl.col("detected").is_not_null()).height
    )

    comparable = binary.filter(pl.col("detected").is_not_null()).with_columns(
        (pl.col("label") == "present").alias("manual"),
    )
    n = comparable.height
    if n == 0:
        return None

    both_present = comparable.filter(pl.col("manual") & pl.col("detected")).height
    both_absent = comparable.filter(~pl.col("manual") & ~pl.col("detected")).height
    manual_only = comparable.filter(pl.col("manual") & ~pl.col("detected")).height
    detector_only = comparable.filter(~pl.col("manual") & pl.col("detected")).height

    observed = (both_present + both_absent) / n
    p_manual = (both_present + manual_only) / n
    p_detector = (both_present + detector_only) / n
    expected = p_manual * p_detector + (1 - p_manual) * (1 - p_detector)
    kappa = None if expected >= 1.0 else (observed - expected) / (1 - expected)

    per_smell = []
    for smell_id in SMELL_IDS:
        rows = comparable.filter(pl.col("smell_id") == smell_id)
        if rows.height == 0:
            continue
        agree = rows.filter(pl.col("manual") == pl.col("detected")).height
        per_smell.append(
            {
                "smell_id": smell_id,
                "judgments": rows.height,
                "agreements": agree,
                "disagreements": rows.height - agree,
            }
        )

    return {
        "judgments": n,
        "agreement_pct": observed * 100.0,
        "kappa": kappa,
        "both_present": both_present,
        "both_absent": both_absent,
        "manual_only": manual_only,
        "detector_only": detector_only,
        "applicability_mismatches": applicability_mismatches,
        "not_applicable_pairs": not_applicable.height,
        "missing_runs": missing_runs,
        "per_smell": per_smell,
    }


def render_agreement_table(agreement):
    """Renders the per-smell agreement breakdown as a LaTeX tabular."""
    lines = [
        "\\begin{tabular}{lccc}",
        "\\toprule",
        "\\textbf{Smell} & \\textbf{Judgments} & \\textbf{Agreements}"
        " & \\textbf{Disagreements} \\\\",
        "\\midrule",
    ]
    for row in agreement["per_smell"]:
        lines.append(
            f"{row['smell_id']} & {row['judgments']} & {row['agreements']}"
            f" & {row['disagreements']} \\\\"
        )
    lines.append("\\midrule")
    kappa = agreement["kappa"]
    kappa_str = f"{kappa:.2f}" if kappa is not None else "n/a"
    lines.append(
        f"\\textbf{{Total}} & {agreement['judgments']}"
        f" & {agreement['both_present'] + agreement['both_absent']}"
        f" & {agreement['manual_only'] + agreement['detector_only']} \\\\"
    )
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    lines.append(f"% Overall agreement: {agreement['agreement_pct']:.1f}%,"
                 f" Cohen's kappa: {kappa_str}")
    return "\n".join(lines)


def audit_macros(agreement):
    """Builds the LaTeX macro name/value pairs for the audit statistics."""
    if agreement is None:
        return {
            "AuditJudgments": "n/a",
            "AuditAgreementPct": "n/a",
            "AuditKappa": "n/a",
            "AuditApplicabilityMismatches": "n/a",
        }
    kappa = agreement["kappa"]
    return {
        "AuditJudgments": str(agreement["judgments"]),
        "AuditAgreementPct": f"{agreement['agreement_pct']:.1f}\\%",
        "AuditKappa": f"{kappa:.2f}" if kappa is not None else "n/a",
        "AuditApplicabilityMismatches": str(agreement["applicability_mismatches"]),
    }
