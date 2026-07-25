import sys
import csv
import json
import argparse
from pathlib import Path

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.generation.adapters import MockAdapter, PROVIDER_MAPPING
from dockerfile_smells.fixtures.prompt_renderer import render_prompt

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_generation():
    parser = argparse.ArgumentParser(description="Dockerfile Study - Main Generation Driver")
    parser.add_argument("--real", action="store_true", help="Run with real live model APIs (requires credentials)")
    args = parser.parse_args()
    
    root = get_repo_root()
    manifest_path = root / "experiment/protocol/manifest.csv"
    results_dir = root / "experiment/results/raw"
    
    if not manifest_path.exists():
        print(f"[FAILURE] Manifest file missing at {manifest_path}. Run create-manifest first!")
        sys.exit(1)
        
    # Read scheduled runs
    with open(manifest_path, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        
    print("==================================================")
    print("      Dockerfile Study - Generation Phase        ")
    print("==================================================")
    print(f"[PROGRESS] Scheduled runs found: {len(reader)}")
    print(f"[PROGRESS] Running in {'REAL API' if args.real else 'MOCK'} mode...", flush=True)
    
    # In real mode, load API keys from SSM Parameter Store or environment
    keys = {}
    if args.real:
        import boto3 # type: ignore
        try:
            ssm = boto3.client("ssm", region_name="us-east-1")
            experiment_id = "dockerfile-smells-study"
            for provider in ["openai", "anthropic", "google", "moonshot"]:
                param_path = f"/dockerfile-study/{experiment_id}/{provider}"
                try:
                    res = ssm.get_parameter(Name=param_path, WithDecryption=True)
                    keys[provider] = res["Parameter"]["Value"]
                except ssm.exceptions.ParameterNotFound:
                    print(f" - [PROGRESS] Parameter {param_path} not found in Parameter Store. Skipping.")
            print("[SUCCESS] AWS SSM credentials retrieved successfully.")
        except Exception as e:
            print(f"[FAILURE] Failed to retrieve SSM Parameter Store keys: {e}")
            sys.exit(1)
            
    # Iterate and generate
    for idx, row in enumerate(reader, 1):
        run_id = row["run_id"]
        service = row["service"]
        model_code = row["model_code"]
        condition = row["condition"]
        
        run_dir = results_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        # Check if already generated to support resuming
        if (run_dir / "outcome.json").exists():
            print(f" - [{idx}/{len(reader)}] Skipping completed run: {run_id}", flush=True)
            continue
            
        print(f"\n[{idx}/{len(reader)}] Generating: {run_id}...", flush=True)
        
        # 1. Render prompt
        prompt = render_prompt(service, condition)
        with open(run_dir / "prompt.txt", "w", encoding="utf-8") as f:
            f.write(prompt)
            
        # 2. Select Adapter (PROVIDER_MAPPING is the single source of truth
        # shared with the pilot runner)
        if not args.real:
            adapter = MockAdapter(model_code)
        else:
            p_name, adapter_class, model_name = PROVIDER_MAPPING[model_code]
            if p_name not in keys:
                raise ValueError(f"API key for provider {p_name} is missing in Parameter Store")
            adapter = adapter_class(model_name, api_key=keys[p_name])
            
        # 3. Generate response
        try:
            res = adapter.generate(prompt)
            raw_response = res["raw_response"]
            extracted_df = res["extracted_dockerfile"]
            
            # Write outputs
            with open(run_dir / "raw_response.txt", "w", encoding="utf-8") as f:
                f.write(raw_response)
                
            if extracted_df:
                with open(run_dir / "Dockerfile", "w", encoding="utf-8") as f:
                    f.write(extracted_df)
                    
            # Write outcome metadata (cost_usd may be None when no pricing
            # entry exists; sampling records the effective configuration)
            outcome_data = {
                "run_id": run_id,
                "service": service,
                "model_code": model_code,
                "condition": condition,
                "generation_outcome": "GENERATION_SUCCESS" if extracted_df else "EXTRACTION_FAILURE",
                "cost_usd": res["cost_usd"],
                "prompt_tokens": res["usage"]["prompt_tokens"],
                "completion_tokens": res["usage"]["completion_tokens"],
                "tokens_estimated": res["usage"].get("estimated", False),
                "sampling": res.get("sampling")
            }
            with open(run_dir / "outcome.json", "w") as f:
                json.dump(outcome_data, f, indent=2)
                
            cost = res["cost_usd"]
            cost_str = f"${cost:.6f}" if cost is not None else "unknown (no pricing entry)"
            print(f" - [SUCCESS] Generation completed (cost: {cost_str}).", flush=True)
            
        except Exception as e:
            print(f" - [FAILURE] Generation failed for {run_id}: {e}", flush=True)
            outcome_data = {
                "run_id": run_id,
                "service": service,
                "model_code": model_code,
                "condition": condition,
                "generation_outcome": "API_INFRASTRUCTURE_FAILURE",
                "cost_usd": 0.0,
                "prompt_tokens": len(prompt) // 4,
                "completion_tokens": 0,
                "tokens_estimated": True,
                "sampling": None
            }
            with open(run_dir / "outcome.json", "w") as f:
                json.dump(outcome_data, f, indent=2)
                
    print("\n==================================================")
    print("      Generation Phase Execution Complete         ")
    print("==================================================")

if __name__ == "__main__":
    run_generation()
