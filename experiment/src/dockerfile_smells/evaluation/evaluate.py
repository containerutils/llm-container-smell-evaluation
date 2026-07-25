import os
import sys
import csv
import json
import subprocess
from pathlib import Path

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.smells.detectors import evaluate_smells
from dockerfile_smells.smells.applicability import load_smell_applicability
from dockerfile_smells.scanners.grype_wrapper import run_grype_scan
from dockerfile_smells.scanners.trivy_wrapper import run_trivy_scan
from dockerfile_smells.evaluation.harness import evaluate_functional_correctness
from dockerfile_smells.infrastructure.container_cli import get_container_cli

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def capture_scanners_metadata(results_dir):
    print(" -> Step 0/5: Capturing scanner database metadata...", flush=True)
    metadata = {
        "grype": {"version": None, "db_status": None},
        "trivy": {"version": None, "db_status": None}
    }
    
    # Capture Grype version
    try:
        res = subprocess.run(["grype", "version"], capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            metadata["grype"]["version"] = res.stdout.strip()
    except Exception as e:
        metadata["grype"]["version_error"] = str(e)
        
    # Capture Grype DB status
    try:
        res = subprocess.run(["grype", "db", "status"], capture_output=True, text=True, timeout=10)
        metadata["grype"]["db_status"] = res.stdout.strip()
    except Exception as e:
        metadata["grype"]["db_error"] = str(e)
        
    # Capture Trivy version
    try:
        res = subprocess.run(["trivy", "--version"], capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            metadata["trivy"]["version"] = res.stdout.strip()
    except Exception as e:
        metadata["trivy"]["version_error"] = str(e)
        
    # Write to scanners_metadata.json
    out_path = results_dir / "scanners_metadata.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    print(f"   - [SUCCESS] Scanners metadata persisted to {out_path}", flush=True)

def evaluate_baselines(results_dir, cli, is_mock):
    root = get_repo_root()
    services = ["ad", "payment", "recommendation"]
    # Frozen per-service smell applicability mask (ADR 011)
    applicability_mask = load_smell_applicability(root / "experiment/config/services.yaml")
    
    print("\n==================================================")
    print("      Evaluating Human-Written Baselines         ")
    print("==================================================")
    
    for service in services:
        run_id = f"baseline-{service}"
        run_dir = results_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        baseline_src = root / f"experiment/baselines/{service}/Dockerfile"
        if not baseline_src.exists():
            continue
            
        dockerfile_path = run_dir / "Dockerfile"
        import shutil
        shutil.copy(baseline_src, dockerfile_path)
        
        outcome_json_path = run_dir / "outcome.json"
        
        # Check if already evaluated to support resuming
        if (run_dir / "smells.json").exists() and (run_dir / "hadolint.json").exists() and (run_dir / "grype.json").exists() and outcome_json_path.exists():
            with open(outcome_json_path, "r") as f_out:
                curr_data = json.load(f_out)
            if "functional_outcome" in curr_data:
                print(f" - Skipping already-evaluated baseline: {run_id}", flush=True)
                continue
                
        print(f"\nEvaluating Baseline: {run_id}...", flush=True)
        
        with open(dockerfile_path, "r", encoding="utf-8") as f_df:
            dockerfile_text = f_df.read()
            
        # Initialize outcome metadata record
        outcome_data = {
            "run_id": run_id,
            "service": service,
            "model_code": "baseline",
            "condition": "baseline",
            "generation_outcome": "GENERATION_SUCCESS",
            "cost_usd": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0
        }
        
        # 1. Evaluate Custom Smells (per-service applicability mask, ADR 011)
        print(" -> Step 1/5: Running custom rule smell detectors...", flush=True)
        try:
            smell_results = evaluate_smells(
                dockerfile_text,
                not_applicable_smells=applicability_mask.get(service, frozenset())
            )
        except Exception as e:
            # A crashing detector must not abort the evaluation phase; the
            # explicit error marker keeps the run distinguishable from a
            # smell-free Dockerfile during aggregation.
            print(f"    - [FAILURE] Smell detection crashed: {e}", flush=True)
            smell_results = {"smell_eval_error": str(e)}
        with open(run_dir / "smells.json", "w") as f_smell:
            json.dump(smell_results, f_smell, indent=2)
            
        # 2. Run Hadolint
        print(" -> Step 2/5: Scanning with Hadolint...", flush=True)
        hadolint_json_path = run_dir / "hadolint.json"
        if is_mock:
            with open(hadolint_json_path, "w") as f_hado:
                f_hado.write("[]")
        else:
            try:
                res_hado = subprocess.run(
                    ["hadolint", "--format", "json", str(dockerfile_path)],
                    capture_output=True, text=True, timeout=60
                )
                with open(hadolint_json_path, "w") as f_hado:
                    f_hado.write(res_hado.stdout.strip() or "[]")
            except Exception as e:
                # Sentinel instead of "[]": a failed lint must not be counted
                # as a clean lint during aggregation.
                print(f"    - [PROGRESS] Hadolint error or skip: {e}", flush=True)
                with open(hadolint_json_path, "w") as f_hado:
                    json.dump({"scan_status": "failed", "error": str(e)}, f_hado)
                    
        # 3. Compile Baseline Image
        print(" -> Step 3/5: Compiling SUT image...", flush=True)
        tag_name = f"experiment-baseline/{service}:latest"
        context_dir = root / f"experiment/fixtures/{service}/context"
        
        build_success = True
        if is_mock:
            print("      [MOCK BUILD] Bypassing slow Docker build during mock rehearsal...", flush=True)
        else:
            build_cmd = [
                cli, "build",
                "--file", str(dockerfile_path),
                "--tag", tag_name
            ]
            if service == "ad":
                build_cmd += ["--build-arg", "OTEL_JAVA_AGENT_VERSION=2.29.0"]
            build_cmd.append(str(context_dir))
            
            try:
                build_proc = subprocess.Popen(
                    build_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                if build_proc.stdout:
                    for line in build_proc.stdout:
                        print(f"      [DOCKER BUILD] {line.strip()}", flush=True)
                build_proc.wait()
                if build_proc.returncode != 0:
                    print(f" -> [FAILURE] Baseline image build failed with exit code {build_proc.returncode}", flush=True)
                    build_success = False
            except Exception as e:
                print(f" -> [FAILURE] Exception during build: {e}", flush=True)
                build_success = False
                
        if not build_success:
            outcome_data["functional_outcome"] = "BUILD_FAILURE"
            outcome_data["image_size_bytes"] = None
            with open(outcome_json_path, "w") as f_out:
                json.dump(outcome_data, f_out, indent=2)
            continue

        # Capture size
        image_size_bytes = None
        try:
            size_res = subprocess.run(
                [cli, "inspect", "--format", "{{.Size}}", tag_name],
                capture_output=True, text=True, timeout=10
            )
            if size_res.returncode == 0 and size_res.stdout.strip():
                image_size_bytes = int(size_res.stdout.strip())
                size_mb = image_size_bytes / (1024 * 1024)
                print(f"   - [SUCCESS] Image size: {size_mb:.1f} MB ({image_size_bytes} bytes)", flush=True)
        except Exception:
            pass
        outcome_data["image_size_bytes"] = image_size_bytes

        # 4. Run Security Scanners
        print(" -> Step 4/5: Running security scans...", flush=True)
        grype_path = run_dir / "grype.json"
        trivy_path = run_dir / "trivy.json"
        
        if is_mock:
            with open(grype_path, "w") as f_grype:
                f_grype.write('{"matches": []}')
            with open(trivy_path, "w") as f_trivy:
                f_trivy.write('{"Results": []}')
        else:
            try:
                raw_scan = run_grype_scan(tag_name)
                with open(grype_path, "w") as f_grype:
                    f_grype.write(raw_scan)
            except Exception as e:
                # Sentinel: a failed scan is missing data, not a clean image
                print(f"    - [PROGRESS] Grype scan failed or bypassed: {e}", flush=True)
                with open(grype_path, "w") as f_grype:
                    json.dump({"scan_status": "failed", "error": str(e)}, f_grype)
            try:
                raw_trivy = run_trivy_scan(tag_name)
                with open(trivy_path, "w") as f_trivy:
                    f_trivy.write(raw_trivy)
            except Exception as e:
                print(f"    - [PROGRESS] Trivy scan failed or bypassed: {e}", flush=True)
                with open(trivy_path, "w") as f_trivy:
                    json.dump({"scan_status": "failed", "error": str(e)}, f_trivy)

        # 5. Boot Compose and Run Oracles
        print(" -> Step 5/5: Evaluating gRPC functional correctness...", flush=True)
        project_name = f"study-run-baseline-{service}"
        if is_mock:
            functional_outcome = "FUNCTIONAL_SUCCESS"
        else:
            functional_outcome = evaluate_functional_correctness(service, tag_name, project_name)
            
        outcome_data["functional_outcome"] = functional_outcome
        with open(outcome_json_path, "w") as f_out:
            json.dump(outcome_data, f_out, indent=2)
            
        print(f" - [SUCCESS] Baseline {run_id} completed successfully (outcome: {functional_outcome}).", flush=True)

def run_evaluation():
    root = get_repo_root()
    manifest_path = root / "experiment/protocol/manifest.csv"
    results_dir = root / "experiment/results/raw"
    
    if not manifest_path.exists():
        print(f"[FAILURE] Manifest file missing at {manifest_path}. Run create-manifest first!")
        sys.exit(1)
        
    with open(manifest_path, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        
    print("==================================================")
    print("      Dockerfile Study - Evaluation Phase        ")
    print("==================================================")
    print(f"[PROGRESS] Scheduled runs found: {len(reader)}", flush=True)
    
    # Capture vulnerability scanners database signatures and versions for reproducibility tracking
    capture_scanners_metadata(results_dir)
    
    is_mock = os.environ.get("MOCK_EVALUATION") == "true"
    
    cli = get_container_cli()
    
    # Frozen per-service smell applicability mask (ADR 011)
    applicability_mask = load_smell_applicability(root / "experiment/config/services.yaml")
    
    for idx, row in enumerate(reader, 1):
        run_id = row["run_id"]
        service = row["service"]
        model_code = row["model_code"]
        condition = row["condition"]
        
        run_dir = results_dir / run_id
        if not run_dir.exists():
            print(f" - [{idx}/{len(reader)}] Skipping un-generated run: {run_id}", flush=True)
            continue
            
        dockerfile_path = run_dir / "Dockerfile"
        outcome_json_path = run_dir / "outcome.json"
        
        # Resume-capable skip check
        if (run_dir / "smells.json").exists() and (run_dir / "hadolint.json").exists() and (run_dir / "grype.json").exists() and outcome_json_path.exists():
            # Check if outcome.json already contains functional_outcome
            with open(outcome_json_path, "r") as f_out:
                curr_data = json.load(f_out)
            if "functional_outcome" in curr_data:
                print(f" - [{idx}/{len(reader)}] Skipping already-evaluated run: {run_id}", flush=True)
                continue
                
        print(f"\n[{idx}/{len(reader)}] Evaluating: {run_id}...", flush=True)
        
        # Load or initialize outcome metadata record
        if outcome_json_path.exists():
            with open(outcome_json_path, "r") as f_out:
                outcome_data = json.load(f_out)
        else:
            outcome_data = {
                "run_id": run_id,
                "service": service,
                "model_code": model_code,
                "condition": condition,
                "generation_outcome": "EXTRACTION_FAILURE" if not dockerfile_path.exists() else "GENERATION_SUCCESS",
                "cost_usd": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0
            }
            
        if not dockerfile_path.exists():
            print(" - [FAILURE] Dockerfile missing. Marking as EXTRACTION_FAILURE.", flush=True)
            outcome_data["functional_outcome"] = "EXTRACTION_FAILURE"
            with open(outcome_json_path, "w") as f_out:
                json.dump(outcome_data, f_out, indent=2)
            continue
            
        with open(dockerfile_path, "r", encoding="utf-8") as f_df:
            dockerfile_text = f_df.read()
            
        # 1. Evaluate Custom Smells (per-service applicability mask, ADR 011)
        print(" -> Step 1/5: Running custom rule smell detectors...", flush=True)
        try:
            smell_results = evaluate_smells(
                dockerfile_text,
                not_applicable_smells=applicability_mask.get(service, frozenset())
            )
        except Exception as e:
            # A crashing detector must not abort the evaluation phase; the
            # explicit error marker keeps the run distinguishable from a
            # smell-free Dockerfile during aggregation.
            print(f"    - [FAILURE] Smell detection crashed: {e}", flush=True)
            smell_results = {"smell_eval_error": str(e)}
        with open(run_dir / "smells.json", "w") as f_smell:
            json.dump(smell_results, f_smell, indent=2)
            
        # 2. Run Hadolint
        print(" -> Step 2/5: Scanning with Hadolint...", flush=True)
        hadolint_json_path = run_dir / "hadolint.json"
        
        if is_mock:
            # Mock hadolint for speed during dry-run rehearsals
            with open(hadolint_json_path, "w") as f_hado:
                f_hado.write("[]")
        else:
            try:
                res_hado = subprocess.run(
                    ["hadolint", "--format", "json", str(dockerfile_path)],
                    capture_output=True, text=True, timeout=60
                )
                with open(hadolint_json_path, "w") as f_hado:
                    f_hado.write(res_hado.stdout.strip() or "[]")
            except Exception as e:
                # Sentinel instead of "[]": a failed lint must not be counted
                # as a clean lint during aggregation.
                print(f"    - [PROGRESS] Hadolint error or skip: {e}", flush=True)
                with open(hadolint_json_path, "w") as f_hado:
                    json.dump({"scan_status": "failed", "error": str(e)}, f_hado)
                
        # 3. Compile SUT Image
        print(" -> Step 3/5: Compiling SUT image...", flush=True)
        tag_name = f"experiment-run/{service}-{model_code}:{condition}"
        context_dir = root / f"experiment/fixtures/{service}/context"
        
        build_success = True
        if is_mock:
            # Mock build success for speed during dry-run rehearsals
            print("      [MOCK BUILD] Bypassing slow Docker build during mock rehearsal...", flush=True)
        else:
            build_cmd = [
                cli, "build",
                "--file", str(dockerfile_path),
                "--tag", tag_name
            ]
            if service == "ad":
                build_cmd += ["--build-arg", "OTEL_JAVA_AGENT_VERSION=2.29.0"]
            build_cmd.append(str(context_dir))
            
            try:
                build_proc = subprocess.Popen(
                    build_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                # Log build steps to terminal dynamically
                if build_proc.stdout:
                    for line in build_proc.stdout:
                        print(f"      [DOCKER BUILD] {line.strip()}", flush=True)
                build_proc.wait()
                
                if build_proc.returncode != 0:
                    print(f" -> [FAILURE] SUT image build failed with exit code {build_proc.returncode}", flush=True)
                    build_success = False
            except Exception as e:
                print(f" -> [FAILURE] Exception during build: {e}", flush=True)
                build_success = False
                
        if not build_success:
            outcome_data["functional_outcome"] = "BUILD_FAILURE"
            outcome_data["image_size_bytes"] = None
            with open(outcome_json_path, "w") as f_out:
                json.dump(outcome_data, f_out, indent=2)
            continue

        # Capture uncompressed image size in bytes for bloat comparison
        image_size_bytes = None
        try:
            size_res = subprocess.run(
                [cli, "inspect", "--format", "{{.Size}}", tag_name],
                capture_output=True, text=True, timeout=10
            )
            if size_res.returncode == 0 and size_res.stdout.strip():
                image_size_bytes = int(size_res.stdout.strip())
                size_mb = image_size_bytes / (1024 * 1024)
                print(f"   - [SUCCESS] Image size: {size_mb:.1f} MB ({image_size_bytes} bytes)", flush=True)
        except Exception:
            pass
        outcome_data["image_size_bytes"] = image_size_bytes

        # 4. Run Security Scanners (Grype & Trivy)
        print(" -> Step 4/5: Running security scans...", flush=True)
        grype_path = run_dir / "grype.json"
        trivy_path = run_dir / "trivy.json"
        
        if is_mock:
            # Mock outputs for speed during dry-run rehearsals
            with open(grype_path, "w") as f_grype:
                f_grype.write('{"matches": []}')
            with open(trivy_path, "w") as f_trivy:
                f_trivy.write('{"Results": []}')
        else:
            # Run Grype
            try:
                raw_scan = run_grype_scan(tag_name)
                with open(grype_path, "w") as f_grype:
                    f_grype.write(raw_scan)
            except Exception as e:
                # Sentinel: a failed scan is missing data, not a clean image
                print(f"    - [PROGRESS] Grype scan failed or bypassed: {e}", flush=True)
                with open(grype_path, "w") as f_grype:
                    json.dump({"scan_status": "failed", "error": str(e)}, f_grype)
                    
            # Run Trivy
            try:
                raw_trivy = run_trivy_scan(tag_name)
                with open(trivy_path, "w") as f_trivy:
                    f_trivy.write(raw_trivy)
            except Exception as e:
                print(f"    - [PROGRESS] Trivy scan failed or bypassed: {e}", flush=True)
                with open(trivy_path, "w") as f_trivy:
                    json.dump({"scan_status": "failed", "error": str(e)}, f_trivy)
                
        # 5. Boot Compose and Run Oracles
        print(" -> Step 5/5: Evaluating gRPC functional correctness...", flush=True)
        project_name = f"study-run-{service}-{model_code}-{condition}"
        
        if is_mock:
            # Mock SUT runtime functional success
            functional_outcome = "FUNCTIONAL_SUCCESS"
        else:
            # evaluate_functional_correctness boots, runs oracle, checks 5s liveness, and tears down
            functional_outcome = evaluate_functional_correctness(service, tag_name, project_name)
        
        # Save merged final outcome record
        outcome_data["functional_outcome"] = functional_outcome
        with open(outcome_json_path, "w") as f_out:
            json.dump(outcome_data, f_out, indent=2)
            
        print(f" - [SUCCESS] Run {run_id} completed successfully (outcome: {functional_outcome}).", flush=True)
        
    # Evaluate human-written upstream baselines identically
    evaluate_baselines(results_dir, cli, is_mock)
        
    print("\n==================================================")
    print("      Evaluation Phase Execution Complete        ")
    print("==================================================")

if __name__ == "__main__":
    run_evaluation()
