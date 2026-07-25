import os
import sys
import json
import time
import argparse
import subprocess
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from dotenv import load_dotenv  # type: ignore

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.infrastructure.container_cli import get_container_cli
from dockerfile_smells.fixtures.prompt_renderer import render_prompt
from dockerfile_smells.generation.adapters import MockAdapter, PROVIDER_MAPPING
from dockerfile_smells.smells.detectors import evaluate_smells
from dockerfile_smells.smells.applicability import load_smell_applicability
from dockerfile_smells.scanners.grype_wrapper import run_grype_scan
from dockerfile_smells.evaluation.harness import evaluate_functional_correctness

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_pilot_workflow():
    parser = argparse.ArgumentParser(description="Dockerfile Study - Pilot Execution Runner")
    parser.add_argument("--real", action="store_true", help="Run pilot with real live model APIs (requires credentials)")
    args = parser.parse_args()

    print("==================================================", flush=True)
    # Status format: [SUCCESS], [FAILURE], [PROGRESS]
    print(f"[PROGRESS] STARTING AUTOMATED END-TO-END {'REAL-API' if args.real else 'MOCK'} PILOT RUN", flush=True)
    print("==================================================", flush=True)
    
    root = get_repo_root()
    results_dir = root / "experiment/results/raw/pilot"
    results_dir.mkdir(parents=True, exist_ok=True)
    
    # Frozen per-service smell applicability mask (ADR 011)
    applicability_mask = load_smell_applicability(root / "experiment/config/services.yaml")
    
    # Load keys if real
    keys = {}
    if args.real:
        secrets_path = root / ".env.secrets"
        if not secrets_path.exists():
            print(f"[FAILURE] Secrets file missing at {secrets_path}. Copy .env.secrets.example first!")
            sys.exit(1)
        print(f"[PROGRESS] Loading secure API keys from {secrets_path}...", flush=True)
        load_dotenv(dotenv_path=str(secrets_path))
        
        keys = {
            "openai": os.environ.get("OPENAI_API_KEY"),
            "anthropic": os.environ.get("ANTHROPIC_API_KEY"),
            "google": os.environ.get("GEMINI_API_KEY"),
            "moonshot": os.environ.get("MOONSHOT_API_KEY")
        }
        
    # 1. Define the 12 Pilot runs (Milestone M11)
    pilot_runs = [
        # Designated model
        {"service": "ad", "model_code": "m1", "condition": "metadata-only", "rep": 1},
        {"service": "ad", "model_code": "m1", "condition": "repository-aware", "rep": 1},
        {"service": "payment", "model_code": "m1", "condition": "metadata-only", "rep": 1},
        {"service": "payment", "model_code": "m1", "condition": "repository-aware", "rep": 1},
        {"service": "recommendation", "model_code": "m1", "condition": "metadata-only", "rep": 1},
        {"service": "recommendation", "model_code": "m1", "condition": "repository-aware", "rep": 1},
        # Remaining models
        {"service": "payment", "model_code": "m2", "condition": "metadata-only", "rep": 1},
        {"service": "payment", "model_code": "m2", "condition": "repository-aware", "rep": 1},
        {"service": "payment", "model_code": "m3", "condition": "metadata-only", "rep": 1},
        {"service": "payment", "model_code": "m3", "condition": "repository-aware", "rep": 1},
        {"service": "payment", "model_code": "m4", "condition": "metadata-only", "rep": 1},
        {"service": "payment", "model_code": "m4", "condition": "repository-aware", "rep": 1},
    ]
    
    pipeline_complete = 0
    functional_successes = 0
    start_time = time.time()
    
    # Mock the gRPC oracles ONLY in mock mode: mock SUT containers cannot
    # answer business RPCs. Real pilots must exercise the actual oracles,
    # otherwise the pilot never validates functional verification.
    with ExitStack() as stack:
        if not args.real:
            stack.enter_context(patch("dockerfile_smells.evaluation.harness.verify_ad_service", return_value=True))
            stack.enter_context(patch("dockerfile_smells.evaluation.harness.verify_payment_service", return_value=True))
            stack.enter_context(patch("dockerfile_smells.evaluation.harness.verify_recommendation_service", return_value=True))
         
        for idx, run in enumerate(pilot_runs, 1):
            s = run["service"]
            m = run["model_code"]
            cond = run["condition"]
            rep = run["rep"]
            
            run_id = f"pilot-{s}-{m}-{cond}-{rep:02d}"
            print(f"\n[PROGRESS] [{idx}/12] Executing Pilot Run: {run_id}", flush=True)
            
            run_dir = results_dir / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            
            # Step A: Render Prompt
            print(" -> Step 1/7: Rendering neutral prompt template...", flush=True)
            prompt_text = render_prompt(s, cond)
            with open(run_dir / "prompt.txt", "w", encoding="utf-8") as f:
                f.write(prompt_text)
                
            # Step B: Generate Dockerfile
            if not args.real:
                print(" -> Step 2/7: Simulating offline LLM generation response...", flush=True)
                adapter = MockAdapter(m)
            else:
                print(f" -> Step 2/7: Executing real LLM generation query ({m.upper()})...", flush=True)
                # PROVIDER_MAPPING is shared with the main-study generation
                # driver so the pilot de-risks exactly the study models
                p_name, adapter_class, model_name = PROVIDER_MAPPING[m]
                if not keys.get(p_name):
                    print(f" -> [FAILURE] Missing key for {p_name}. Skipping run.", flush=True)
                    continue
                adapter = adapter_class(model_name, api_key=keys[p_name])
                
            gen_res = adapter.generate(prompt_text)
            
            raw_response = gen_res["raw_response"]
            extracted_df = gen_res["extracted_dockerfile"]
            
            with open(run_dir / "raw_response.txt", "w", encoding="utf-8") as f:
                f.write(raw_response)
                
            if not extracted_df:
                print(f" -> [FAILURE] Dockerfile extraction failed for {run_id}", flush=True)
                continue
                
            print(" -> Step 3/7: Applying 10-point deterministic extraction...", flush=True)
            dockerfile_path = run_dir / "Dockerfile"
            with open(dockerfile_path, "w", encoding="utf-8") as f:
                f.write(extracted_df)
                
            # Step C: Run Custom Smell Detectors (applicability mask, ADR 011)
            print(" -> Step 4/7: Scanning with custom rule-based smell detectors...", flush=True)
            smell_res = evaluate_smells(
                extracted_df,
                not_applicable_smells=applicability_mask.get(s, frozenset())
            )
            with open(run_dir / "smells.json", "w") as f:
                json.dump(smell_res, f, indent=2)
                
            # Step D: Run Hadolint
            print(" -> Step 5/7: Scanning with Hadolint linter...", flush=True)
            hadolint_path = run_dir / "hadolint.json"
            try:
                res_hado = subprocess.run(
                    ["hadolint", "--format", "json", str(dockerfile_path)],
                    capture_output=True, text=True, timeout=10
                )
                with open(hadolint_path, "w") as f:
                    f.write(res_hado.stdout.strip() or "[]")
            except Exception as e:
                print(f" -> [PROGRESS] Hadolint bypass or error: {e}", flush=True)
                with open(hadolint_path, "w") as f:
                    f.write("[]")
                    
            # Step E: Compile SUT Image
            print(" -> Step 6/7: Compiling SUT image...", flush=True)
            tag_name = f"experiment-pilot/{s}-{m}:{cond}"
            context_dir = root / f"experiment/fixtures/{s}/context"
            
            print(f"    - [PROGRESS] Building local Docker SUT image: '{tag_name}' (streaming logs)...", flush=True)
            cli = get_container_cli()
            build_cmd = [
                cli, "build",
                "--file", str(dockerfile_path),
                "--tag", tag_name
            ]
            if s == "ad":
                build_cmd += ["--build-arg", "OTEL_JAVA_AGENT_VERSION=2.29.0"]
                
            build_cmd.append(str(context_dir))
            
            # Stream Docker build progress in real-time for 100% visibility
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
                    print(f" -> [FAILURE] Docker build failed for {run_id} with exit code {build_proc.returncode}", flush=True)
                    continue
            except Exception as e:
                print(f" -> [FAILURE] Exception occurred during Docker build: {e}", flush=True)
                continue
                
            # Step F: Run Grype Scanner
            print(" -> Step 7/7: Executing security and dependency scans...", flush=True)
            print("    - [PROGRESS] Running Grype offline scanner...", flush=True)
            grype_path = run_dir / "grype.json"
            try:
                raw_scan = run_grype_scan(tag_name)
                with open(grype_path, "w") as f:
                    f.write(raw_scan)
            except Exception as e:
                print(f"    - [PROGRESS] Grype scan bypass or error: {e}", flush=True)
                with open(grype_path, "w") as f:
                    f.write("{}")
                    
            # Step G: Execute SUT Runtime and Business Oracle
            print("    - [PROGRESS] Booting Compose harness & running business RPC...", flush=True)
            project_name = f"pilot-run-{s}-{m}-{cond}"
            
            outcome = evaluate_functional_correctness(s, tag_name, project_name)
            
            # Save run results
            run_record = {
                "run_id": run_id,
                "service": s,
                "model_code": m,
                "condition": cond,
                "repetition": rep,
                "functional_outcome": outcome,
                "cost_usd": gen_res["cost_usd"],
                "prompt_tokens": gen_res["usage"]["prompt_tokens"],
                "completion_tokens": gen_res["usage"]["completion_tokens"],
                "tokens_estimated": gen_res["usage"].get("estimated", False),
                "sampling": gen_res.get("sampling")
            }
            with open(run_dir / "outcome.json", "w") as f:
                json.dump(run_record, f, indent=2)
                
            # Pipeline-complete means the whole chain ran end-to-end (build,
            # boot, oracle invocation) even if the business RPC found a defect.
            # Functional successes are reported separately for transparency.
            if outcome == "FUNCTIONAL_SUCCESS":
                functional_successes += 1
            if outcome in ["FUNCTIONAL_SUCCESS", "RPC_FAILURE"]:
                print(f" -> [SUCCESS] Pilot Run {run_id} completed the pipeline (outcome: {outcome})!", flush=True)
                pipeline_complete += 1
            else:
                print(f" -> [FAILURE] Pilot Run {run_id} failed with outcome: {outcome}", flush=True)
                
    duration = time.time() - start_time
    print("\n==================================================", flush=True)
    print("  [SUCCESS] automated end-to-end pilot completed  ", flush=True)
    print("==================================================", flush=True)
    print("Total Runs: 12", flush=True)
    print(f"Pipeline-Complete Runs:  {pipeline_complete} / 12", flush=True)
    print(f"Functional Successes:    {functional_successes} / 12", flush=True)
    print(f"Execution Duration: {duration:.2f} seconds", flush=True)
    
    if pipeline_complete == 12:
        print("[SUCCESS] All 12 pilot generations executed the full pipeline cleanly!", flush=True)
        sys.exit(0)
    else:
        print("[FAILURE] Some pilot runs failed verification. Check logs.", flush=True)
        sys.exit(1)

if __name__ == "__main__":
    run_pilot_workflow()
