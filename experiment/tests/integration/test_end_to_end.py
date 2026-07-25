import os
import csv
import json
import shutil
import hashlib
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import polars as pl

from dockerfile_smells.infrastructure.create_manifest import create_manifest
from dockerfile_smells.generation.generate import run_generation
from dockerfile_smells.evaluation.evaluate import run_evaluation
from dockerfile_smells.analysis.aggregate import run_aggregation
from dockerfile_smells.analysis.analyse import run_analysis

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent

# Every pipeline module resolves the repository root through its own
# module-level get_repo_root(). Redirecting all of them into the sandbox is
# what guarantees the test cannot touch real study evidence.
REPO_ROOT_PATCH_TARGETS = [
    "dockerfile_smells.infrastructure.create_manifest.get_repo_root",
    "dockerfile_smells.fixtures.prompt_renderer.get_repo_root",
    "dockerfile_smells.generation.generate.get_repo_root",
    "dockerfile_smells.evaluation.evaluate.get_repo_root",
    "dockerfile_smells.analysis.aggregate.get_repo_root",
    "dockerfile_smells.analysis.analyse.get_repo_root",
]

def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def _snapshot_protected_artifacts(root):
    """
    Hashes the real study evidence and generated paper artifacts that the
    pipeline stages write to, so the test can prove it never modified them.
    """
    protected = [
        root / "experiment/protocol/manifest.csv",
        root / "experiment/protocol/audit-sample.csv",
        root / "experiment/results/derived/runs.parquet",
        root / "experiment/results/derived/runs.csv",
        root / "latex/generated/results-macros.tex",
        root / "latex/generated/tables/context-effects.tex",
        root / "latex/generated/tables/functional-outcomes.tex",
        root / "latex/generated/tables/smell-prevalence.tex",
    ]
    return {str(p): _sha256(p) for p in protected if p.exists()}

def test_full_end_to_end_pipeline_rehearsal(tmp_path):
    """
    Core Integration Test:
    Natively imports and runs the entire 5-stage experimental study pipeline
    from manifest generation all the way to final LaTeX table compilation,
    proving 100% syntactic and structural soundness completely offline.

    Regression (test isolation): the pipeline previously executed against the
    real repository root, overwriting raw run evidence, deleting and
    regenerating results/derived/runs.parquet from mock data, and clobbering
    latex/generated tables and macros with mock statistics. The test now runs
    inside an isolated sandbox and asserts that the real repository's
    protected artifacts are byte-identical afterwards.
    """
    real_root = get_repo_root()
    before = _snapshot_protected_artifacts(real_root)

    # 1. Build the sandbox: copy the frozen read-only inputs the pipeline
    # needs (config, fixtures, prompt templates); everything else is created
    # by the pipeline stages themselves.
    sandbox = tmp_path / "study-sandbox"
    for rel in ["experiment/config", "experiment/fixtures", "experiment/prompts"]:
        src = real_root / rel
        assert src.exists(), f"Required pipeline input missing: {src}"
        shutil.copytree(src, sandbox / rel)

    protocol_dir = sandbox / "experiment/protocol"
    raw_dir = sandbox / "experiment/results/raw"
    derived_dir = sandbox / "experiment/results/derived"
    latex_dir = sandbox / "latex/generated"
    raw_dir.mkdir(parents=True)

    with ExitStack() as stack:
        for target in REPO_ROOT_PATCH_TARGETS:
            stack.enter_context(patch(target, return_value=sandbox))

        # 2. Execute Manifest Generation (M10)
        print("[TEST] Stage 1/5: Running manifest generation...", flush=True)
        create_manifest()

        assert (protocol_dir / "manifest.csv").exists(), "manifest.csv was not generated!"
        assert (protocol_dir / "audit-sample.csv").exists(), "audit-sample.csv was not generated!"

        # To make the test run instantly, truncate the sandbox manifest to
        # just 3 representative runs
        with open(protocol_dir / "manifest.csv", "r", encoding="utf-8") as f:
            reader = list(csv.DictReader(f))

        short_manifest = reader[:3]

        with open(protocol_dir / "manifest.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=reader[0].keys())
            writer.writeheader()
            writer.writerows(short_manifest)

        # 3. Execute Mock Generation (M13)
        print("[TEST] Stage 2/5: Running generation driver...", flush=True)
        # Mock sys.argv to run without --real API flag
        with patch("sys.argv", ["generate.py"]):
            run_generation()

        for run in short_manifest:
            run_dir = raw_dir / run["run_id"]
            assert run_dir.exists(), f"Raw directory missing for: {run['run_id']}"
            assert (run_dir / "prompt.txt").exists(), f"Prompt file missing for: {run['run_id']}"
            assert (run_dir / "raw_response.txt").exists(), f"Raw response missing for: {run['run_id']}"
            assert (run_dir / "Dockerfile").exists(), f"Dockerfile missing for: {run['run_id']}"
            assert (run_dir / "outcome.json").exists(), f"Outcome metadata missing for: {run['run_id']}"

        # 4. Execute Mock Evaluation (M14)
        print("[TEST] Stage 3/5: Running SUT evaluation driver...", flush=True)
        # Force MOCK_EVALUATION=true to bypass slow Docker builds, scanners, and Compose waits
        os.environ["MOCK_EVALUATION"] = "true"
        try:
            run_evaluation()
        finally:
            del os.environ["MOCK_EVALUATION"]

        for run in short_manifest:
            run_dir = raw_dir / run["run_id"]
            assert (run_dir / "smells.json").exists(), f"Smells JSON missing for: {run['run_id']}"
            assert (run_dir / "hadolint.json").exists(), f"Hadolint JSON missing for: {run['run_id']}"
            assert (run_dir / "grype.json").exists(), f"Grype JSON missing for: {run['run_id']}"

            with open(run_dir / "outcome.json", "r") as f_out:
                out_data = json.load(f_out)
            assert "functional_outcome" in out_data, f"Functional outcome missing from outcome.json for: {run['run_id']}"

        # 5. Execute Dataset Aggregation (M15)
        print("[TEST] Stage 4/5: Running dataset aggregator...", flush=True)
        run_aggregation()

        assert (derived_dir / "runs.parquet").exists(), "runs.parquet was not generated by aggregator!"
        assert (derived_dir / "runs.csv").exists(), "runs.csv was not generated by aggregator!"

        # Verify dataset format and schema: 3 truncated runs + 3 baseline
        # slots (baseline Dockerfiles are not shipped into the sandbox, so
        # their records aggregate as MISSING rows)
        df = pl.read_parquet(derived_dir / "runs.parquet")
        assert df.height == 6, f"Aggregated dataset height is {df.height} (expected 6)"

        # 6. Execute Analysis and LaTeX Compilation (M16)
        print("[TEST] Stage 5/5: Running statistical and paper analysis...", flush=True)
        run_analysis()

        assert (latex_dir / "results-macros.tex").exists(), "results-macros.tex is missing!"
        assert (latex_dir / "tables/smell-prevalence.tex").exists(), "smell-prevalence.tex is missing!"
        assert (latex_dir / "tables/functional-outcomes.tex").exists(), "functional-outcomes.tex is missing!"
        assert (latex_dir / "tables/context-effects.tex").exists(), "context-effects.tex is missing!"

    # 7. Isolation guarantee: the real repository's study evidence and
    # generated paper artifacts must be byte-identical to before the test.
    after = _snapshot_protected_artifacts(real_root)
    assert after == before, (
        "The integration test modified protected real-repository artifacts: "
        + ", ".join(sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)))
    )

    print("[TEST] [SUCCESS] Sandboxed end-to-end dry-run integration test completed successfully.", flush=True)
