import os
import sys
import json
import time
import shutil
import subprocess
from pathlib import Path
from dotenv import load_dotenv  # type: ignore

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.fixtures.prompt_renderer import render_prompt
from dockerfile_smells.generation.adapters import (
    OpenAIAdapter,
    AnthropicAdapter,
    GoogleAdapter,
    MoonshotAdapter
)
from dockerfile_smells.smells.detectors import evaluate_smells
from dockerfile_smells.smells.applicability import load_smell_applicability
from dockerfile_smells.evaluation.harness import evaluate_functional_correctness
from dockerfile_smells.infrastructure.container_cli import get_container_cli

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_rehearsal_workflow():
    root = get_repo_root()
    secrets_path = root / ".env.secrets"
    rehearsal_dir = root / "experiment/results/raw/rehearsal"
    
    # Frozen per-service smell applicability mask (ADR 011)
    applicability_mask = load_smell_applicability(root / "experiment/config/services.yaml")
    
    if not secrets_path.exists():
        print(f"[FAILURE] Local secrets file {secrets_path} does not exist!")
        print(" -> Please copy '.env.secrets.example' to '.env.secrets' and fill in your keys first.")
        sys.exit(1)
        
    print(f"[PROGRESS] Loading secure API keys from {secrets_path}...", flush=True)
    load_dotenv(dotenv_path=str(secrets_path))
    
    keys = {
        "openai": os.environ.get("OPENAI_API_KEY"),
        "anthropic": os.environ.get("ANTHROPIC_API_KEY"),
        "google": os.environ.get("GEMINI_API_KEY"),
        "moonshot": os.environ.get("MOONSHOT_API_KEY")
    }
    
    print("==================================================")
    print("  Dockerfile Study - Live API & SUT Rehearsal     ")
    print("==================================================")

    # One run per provider / service combination; extend this list to add more
    rehearsal_runs = [
        {"service": "ad", "model_code": "m1", "condition": "metadata-only", "provider": "openai", "class": OpenAIAdapter, "model": "gpt-5.6"},
        {"service": "payment", "model_code": "m2", "condition": "repository-aware", "provider": "anthropic", "class": AnthropicAdapter, "model": "claude-sonnet-5"},
        {"service": "recommendation", "model_code": "m3", "condition": "metadata-only", "provider": "google", "class": GoogleAdapter, "model": "gemini-3.6-flash"},
        {"service": "payment", "model_code": "m4", "condition": "repository-aware", "provider": "moonshot", "class": MoonshotAdapter, "model": "kimi-k3"}
    ]
    
    n_runs = len(rehearsal_runs)
    print(f"[PROGRESS] Executing a {n_runs}-run live API SUT compilation & oracle rehearsal...")

    # Always start from a clean slate so no files from a previous run
    # (potentially with a different model or fixture version) are mixed in.
    if rehearsal_dir.exists():
        shutil.rmtree(rehearsal_dir)
    rehearsal_dir.mkdir(parents=True)
    successful_runs = 0
    total_cost = 0.0
    cli = get_container_cli()
    
    start_time = time.time()
    
    for idx, run in enumerate(rehearsal_runs, 1):
        s = run["service"]
        m = run["model_code"]
        cond = run["condition"]
        prov = run["provider"]
        model_name = run["model"]
        
        run_id = f"rehearsal-{s}-{m}-{cond}-01"
        print(f"\n[PROGRESS] [{idx}/{n_runs}] Executing Live Rehearsal Run: {run_id}", flush=True)
        
        run_dir = rehearsal_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Render prompt
        print(" -> Step 1/6: Rendering neutral prompt template...", flush=True)
        prompt_text = render_prompt(s, cond)
        with open(run_dir / "prompt.txt", "w", encoding="utf-8") as f:
            f.write(prompt_text)
            
        # 2. Query Live API
        print(f" -> Step 2/6: Executing live LLM query to {model_name}...", flush=True)
        api_key = keys.get(prov)
        if not api_key:
            print(f" -> [FAILURE] Missing key for {prov}. Skipping run.", flush=True)
            continue
            
        try:
            adapter = run["class"](model_name, api_key=api_key)
            gen_res = adapter.generate(prompt_text)
            raw_response = gen_res["raw_response"]
            extracted_df = gen_res["extracted_dockerfile"]
            # cost may be None when no pricing entry exists for the model
            cost = gen_res["cost_usd"]
            total_cost += cost if cost is not None else 0.0
            
            with open(run_dir / "raw_response.txt", "w", encoding="utf-8") as f:
                f.write(raw_response)
                
            if not extracted_df:
                print(f" -> [FAILURE] Dockerfile extraction failed for {run_id} (prose or multiple fences detected)", flush=True)
                with open(run_dir / "outcome.json", "w") as f:
                    json.dump({
                        "run_id": run_id, "service": s, "model_code": m,
                        "condition": cond, "repetition": 1,
                        "functional_outcome": "EXTRACTION_FAILURE",
                        "cost_usd": cost,
                        "prompt_tokens": gen_res["usage"]["prompt_tokens"],
                        "completion_tokens": gen_res["usage"]["completion_tokens"],
                        "image_size_bytes": None
                    }, f, indent=2)
                continue
                
            dockerfile_path = run_dir / "Dockerfile"
            with open(dockerfile_path, "w", encoding="utf-8") as f:
                f.write(extracted_df)
                
            cost_str = f"${cost:.6f}" if cost is not None else "unknown (no pricing entry)"
            print(f"   - [SUCCESS] Live response received. Cost: {cost_str}", flush=True)
            
        except Exception as e:
            print(f" -> [FAILURE] API connection failed: {e}", flush=True)
            continue
            
        # 3. Custom Smell Scan (applicability mask, ADR 011)
        print(" -> Step 3/6: Scanning generated Dockerfile with custom smell detectors...", flush=True)
        smell_res = evaluate_smells(
            extracted_df,
            not_applicable_smells=applicability_mask.get(s, frozenset())
        )
        with open(run_dir / "smells.json", "w") as f:
            json.dump(smell_res, f, indent=2)
        print(f"   - [SUCCESS] Detected smells: {smell_res['metrics']['present_smells']} / {smell_res['metrics']['applicable_smells']}", flush=True)
        
        # 4. Hadolint Linter
        print(" -> Step 4/6: Scanning with Hadolint linter...", flush=True)
        hadolint_path = run_dir / "hadolint.json"
        try:
            res_hado = subprocess.run(
                ["hadolint", "--format", "json", str(dockerfile_path)],
                capture_output=True, text=True, timeout=10
            )
            with open(hadolint_path, "w") as f:
                f.write(res_hado.stdout.strip() or "[]")
        except Exception as e:
            print(f"    - Hadolint error: {e}", flush=True)
            
        # 5. Compile SUT Image Natively (Docker or Podman)
        tag_name = f"experiment-rehearsal/{s}-{m}:{cond}"
        context_dir = root / f"experiment/fixtures/{s}/context"
        
        print(" -> Step 5/6: Compiling generated SUT image...", flush=True)
        print(f"    - [PROGRESS] Building local image '{tag_name}' (streaming logs)...", flush=True)
        build_cmd = [
            cli, "build",
            "--file", str(dockerfile_path),
            "--tag", tag_name
        ]
        if s == "ad":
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
                print(f" -> [FAILURE] SUT compile failed with code {build_proc.returncode}", flush=True)
                with open(run_dir / "outcome.json", "w") as f:
                    json.dump({
                        "run_id": run_id, "service": s, "model_code": m,
                        "condition": cond, "repetition": 1,
                        "functional_outcome": "BUILD_FAILURE",
                        "cost_usd": cost,
                        "prompt_tokens": gen_res["usage"]["prompt_tokens"],
                        "completion_tokens": gen_res["usage"]["completion_tokens"],
                        "image_size_bytes": None
                    }, f, indent=2)
                continue
        except Exception as e:
            print(f" -> [FAILURE] Exception during build: {e}", flush=True)
            with open(run_dir / "outcome.json", "w") as f:
                json.dump({
                    "run_id": run_id, "service": s, "model_code": m,
                    "condition": cond, "repetition": 1,
                    "functional_outcome": "BUILD_FAILURE",
                    "cost_usd": cost,
                    "prompt_tokens": gen_res["usage"]["prompt_tokens"],
                    "completion_tokens": gen_res["usage"]["completion_tokens"],
                    "image_size_bytes": None
                }, f, indent=2)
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
        except Exception as e:
            print(f"   - Image size query failed: {e}", flush=True)

        # 6. Execute SUT Runtime & Business Oracles
        print(" -> Step 6/6: Booting Compose cluster & executing gRPC business oracle...", flush=True)
        project_name = f"rehearsal-run-{s}-{m}-{cond}"
        
        # evaluate_functional_correctness handles compose up, health check, oracle verification, and cleanup
        outcome = evaluate_functional_correctness(s, tag_name, project_name)
        
        # Save outcome json
        run_record = {
            "run_id": run_id,
            "service": s,
            "model_code": m,
            "condition": cond,
            "repetition": 1,
            "functional_outcome": outcome,
            "cost_usd": cost,
            "prompt_tokens": gen_res["usage"]["prompt_tokens"],
            "completion_tokens": gen_res["usage"]["completion_tokens"],
            "image_size_bytes": image_size_bytes
        }
        with open(run_dir / "outcome.json", "w") as f:
            json.dump(run_record, f, indent=2)
            
        if outcome == "FUNCTIONAL_SUCCESS":
            print(f" -> [SUCCESS] Rehearsal Run {run_id} completed with FUNCTIONAL_SUCCESS!", flush=True)
            successful_runs += 1
        else:
            print(f" -> [FAILURE] Rehearsal Run {run_id} failed with outcome: {outcome}", flush=True)
            
    duration = time.time() - start_time
    print("\n==================================================")
    print("      Live Rehearsal Execution Completed          ")
    print("==================================================")
    print(f"Total Runs Attempted: {n_runs}")
    print(f"Successful SUT Runs:  {successful_runs} / {n_runs}")
    print(f"Total API Cost:       ${total_cost:.6f}")
    print(f"Execution Duration:   {duration:.2f} seconds")
    print(f"All raw results saved in {rehearsal_dir} for inspection.")

    if successful_runs == n_runs:
        print(f"[SUCCESS] All {n_runs} live API SUT rehearsal runs completed successfully!")
        sys.exit(0)
    else:
        print(f"[FAILURE] {n_runs - successful_runs} of {n_runs} SUT runs failed or did not compile. Check logs.")
        sys.exit(1)

if __name__ == "__main__":
    run_rehearsal_workflow()
