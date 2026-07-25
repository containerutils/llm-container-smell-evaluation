import sys
import shutil
import subprocess
from pathlib import Path

def log_progress(msg):
    print(f"[PROGRESS] {msg}", flush=True)

def log_success(msg):
    print(f"[SUCCESS] {msg}", flush=True)

def log_failure(msg):
    print(f"[FAILURE] {msg}", flush=True)

def get_repo_root():
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "justfile").exists():
            return parent
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_cmd(cmd, cwd, env=None):
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env)
    if res.returncode != 0:
        print("--- STDOUT ---")
        print(res.stdout)
        print("--- STDERR ---")
        print(res.stderr)
        raise RuntimeError(f"Command {' '.join(cmd)} failed with exit code {res.returncode}")
    return res

def execute_anonymous_evaluation_pipeline():
    print("==================================================", flush=True)
    print("  Dockerfile Study - Anonymous Cloud Evaluation   ", flush=True)
    print("==================================================", flush=True)
    
    root = get_repo_root()
    target_dir = root.parent / "dockerfile-smells-study"
    
    # 0. Check README-forcopy.md exists
    readme_for_copy = root / "README-forcopy.md"
    if not readme_for_copy.exists():
        log_failure(f"Template README-forcopy.md is missing at {readme_for_copy}!")
        sys.exit(1)
        
    # Check manifest.csv exists (frozen study manifest), generate if missing
    manifest_path = root / "experiment/protocol/manifest.csv"
    if not manifest_path.exists():
        log_progress("Main study manifest.csv is missing. Generating manifest...")
        run_cmd(["just", "create-manifest"], cwd=root)
        
    # 1. Clean and recreate the target folder
    if target_dir.exists():
        log_progress(f"Cleaning existing anonymized target folder: {target_dir}...")
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    log_success(f"Clean anonymized folder created at: {target_dir}")
    
    # 2. Copy only technically relevant files/folders (ADR 007 compliant)
    items_to_copy = [
        ("experiment/src", "experiment/src"),
        ("experiment/config", "experiment/config"),
        ("experiment/fixtures", "experiment/fixtures"),
        ("experiment/harness", "experiment/harness"),
        ("experiment/infra", "experiment/infra"),
        ("experiment/baselines", "experiment/baselines"),
        ("experiment/protocol/manifest.csv", "experiment/protocol/manifest.csv"),
        ("experiment/prompts", "experiment/prompts"),
        ("experiment/pyproject.toml", "experiment/pyproject.toml"),
        ("flake.nix", "flake.nix"),
        ("flake.lock", "flake.lock"),
        ("justfile", "justfile"),
        ("opentelemetry-demo/pb", "opentelemetry-demo/pb"),
    ]
    
    # Copy completed local raw generations if they exist, so they are migrated to the anonymous folder
    if (root / "experiment/results/raw").exists():
        items_to_copy.append(("experiment/results/raw", "experiment/results/raw"))
    
    # Include secrets if they exist locally so the study-aws command has keys
    secrets_file = root / ".env.secrets"
    if secrets_file.exists():
        items_to_copy.append((".env.secrets", ".env.secrets"))
    else:
        log_progress("No .env.secrets found in current workspace. Ensure AWS/LLM keys are present in shell environment before running evaluation.")
        
    log_progress("Copying technically relevant study assets...")
    for src_rel, dest_rel in items_to_copy:
        src_path = root / src_rel
        dest_path = target_dir / dest_rel
        if not src_path.exists():
            log_failure(f"Required file/folder missing in workspace: {src_rel}")
            sys.exit(1)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if src_path.is_dir():
            shutil.copytree(src_path, dest_path)
        else:
            shutil.copy2(src_path, dest_path)
            
    # Rename README-forcopy.md to README.md in the target folder
    shutil.copy2(readme_for_copy, target_dir / "README.md")
    
    # Create empty LaTeX results dirs so that analyse and plot can write outputs
    (target_dir / "latex/generated/tables").mkdir(parents=True, exist_ok=True)
    (target_dir / "latex/generated/figures").mkdir(parents=True, exist_ok=True)
    (target_dir / "latex/generated/figures_per_service").mkdir(parents=True, exist_ok=True)
    log_success("Codebase successfully anonymized and filtered.")
    
    # 3. Initialize fresh double-blind compliant Git repository in target
    log_progress("Initializing fresh, anonymous Git repository in target folder...")
    run_cmd(["git", "init"], cwd=target_dir)
    run_cmd(["git", "config", "user.name", "Anonymous Author"], cwd=target_dir)
    run_cmd(["git", "config", "user.email", "anonymous@example.com"], cwd=target_dir)
    
    # Create an anonymous gitignore to ignore credentials and results caches
    gitignore_content = (
        ".env.secrets\n"
        ".venv/\n"
        "venv/\n"
        ".direnv/\n"
        "**/.terraform/\n"
        "**/*.tfstate*\n"
        "**/__pycache__/\n"
        "**/*.pyc\n"
    )
    with open(target_dir / ".gitignore", "w", encoding="utf-8") as f:
        f.write(gitignore_content)
        
    run_cmd(["git", "add", "."], cwd=target_dir)
    run_cmd(["git", "commit", "-m", "[SUCCESS] Initial commit of double-blind supplemental replication package"], cwd=target_dir)
    log_success("Anonymous Git repository successfully committed (0% author metadata remaining).")
    
    # 4. Trigger the entire AWS cloud study from the anonymized workspace
    import os
    is_rehearsal = os.environ.get("ANONYMOUS_REHEARSAL", "").lower() in ("true", "1", "yes")

    if is_rehearsal:
        log_progress("TRIGGERING AUTOMATED AWS REHEARSAL (8 RUNS) FROM ANONYMOUS WORKSPACE...")
        log_progress("This executes 'just rehearsal-aws args=--real' in the clean target directory...")
        just_cmd = ["rehearsal-aws", "args=--real"]
    else:
        log_progress("TRIGGERING AUTOMATED MAIN AWS EVALUATION STUDY FROM ANONYMOUS WORKSPACE...")
        log_progress("This executes 'just study-aws' in the clean target directory...")
        just_cmd = ["study-aws"]
    
    try:
        # Launch using Nix develop wrapper to inherit the reproducible toolchain (ADR 006)
        subprocess.run(["nix", "develop", "--command", "just"] + just_cmd, cwd=str(target_dir), check=True)
        
        if is_rehearsal:
            log_success("AWS REHEARSAL STUDY COMPLETED SUCCESSFULLY FROM ANONYMOUS WORKSPACE!")
        else:
            log_success("MAIN AWS EVALUATION STUDY COMPLETED SUCCESSFULLY FROM ANONYMOUS WORKSPACE!")
            
        print("\n==================================================", flush=True)
        if is_rehearsal:
            print("          Anonymous Rehearsal Complete            ", flush=True)
        else:
            print("          Anonymous Evaluation Complete           ", flush=True)
        print("==================================================", flush=True)
        print(f" - Anonymized Repository: {target_dir}", flush=True)
        if is_rehearsal:
            print(" - Raw Results:            experiment/results/raw/rehearsal-aws/ (synced from S3)", flush=True)
        else:
            print(" - Raw Results:            experiment/results/raw/ (synced from S3)", flush=True)
        print(" - Merged Dataset:         experiment/results/derived/runs.csv", flush=True)
        print(" - Compiled Figures:       latex/generated/figures/ (rendered)", flush=True)
        print(" - Compiled Tables:        latex/generated/tables/ (macros)", flush=True)
        print("==================================================\n", flush=True)
        sys.exit(0)
    except subprocess.CalledProcessError as e:
        if is_rehearsal:
            log_failure(f"AWS rehearsal runner failed during anonymous execution: {e}")
        else:
            log_failure(f"Main AWS study runner failed during anonymous execution: {e}")
        sys.exit(1)

if __name__ == "__main__":
    execute_anonymous_evaluation_pipeline()
