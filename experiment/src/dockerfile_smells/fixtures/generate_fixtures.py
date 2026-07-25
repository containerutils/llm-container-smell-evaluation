import os
import sys
import shutil
import json
import yaml  # type: ignore
import hashlib
import fnmatch
import subprocess
from pathlib import Path

def get_repo_root():
    # File is in experiment/src/dockerfile_smells/fixtures/generate_fixtures.py
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def calculate_sha256(file_path):
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def matches_any_pattern(path, patterns):
    for pattern in patterns:
        if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(Path(path).name, pattern):
            return True
    return False

def matches_glob_pattern(rel_path_str, pattern):
    # Convert glob pattern to standard fnmatch pattern
    # ** matches any subdirectory sequence, so replacing with * is very compatible
    fn_pattern = pattern.replace("**", "*")
    return fnmatch.fnmatch(rel_path_str, fn_pattern)

def is_text_file(file_path):
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            f.read(4096)
        return True
    except Exception:
        return False

def get_project_commit(root):
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(root), capture_output=True, text=True, check=True
        )
        return res.stdout.strip()
    except Exception:
        return "unknown-commit"

def get_locked_source_commit(root):
    """
    Reads the pinned upstream benchmark commit from source.lock.yaml so the
    fixture provenance always matches the lock (no hardcoded duplicate).
    Fails loudly when the lock file is missing or malformed.
    """
    lock_path = Path(root) / "experiment/config/source.lock.yaml"
    if not lock_path.exists():
        raise FileNotFoundError(
            f"source.lock.yaml missing at {lock_path}. Run prepare-source first!"
        )
    with open(lock_path, "r", encoding="utf-8") as f:
        lock_data = yaml.safe_load(f)
    commit = (lock_data or {}).get("commit")
    if not commit:
        raise ValueError(f"source.lock.yaml at {lock_path} does not define a 'commit' key.")
    return commit

def strip_hashes_from_requirements(content):
    lines = content.splitlines()
    clean_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("--hash"):
            continue
        # Remove trailing backslash if it exists
        if stripped.endswith("\\"):
            line_val = stripped[:-1].strip()
        else:
            line_val = stripped
        if line_val:
            clean_lines.append(line_val)
    return "\n".join(clean_lines)

def generate_fixtures():
    root = get_repo_root()
    services_config_path = root / "experiment/config/services.yaml"
    
    if not services_config_path.exists():
        print(f"[FAILURE] services.yaml missing at {services_config_path}")
        sys.exit(1)
        
    with open(services_config_path, "r") as f:
        config = yaml.safe_load(f)
        
    services = config["services"]
    prohibited_patterns = config["prohibited_patterns"]
    
    source_dir = root / "experiment/source/opentelemetry-demo"
    fixtures_dir = root / "experiment/fixtures"
    
    project_commit = get_project_commit(root)
    source_commit = get_locked_source_commit(root)
    
    for service_id, service_info in services.items():
        print(f"[PROGRESS] Generating sanitized fixtures for service: {service_id}")
        
        dest_dir = fixtures_dir / service_id
        context_dir = dest_dir / "context"
        
        # 1. Clean destination
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        context_dir.mkdir(parents=True, exist_ok=True)
        
        # 2. Find and copy matching files from benchmark source
        inclusion_patterns = service_info["inclusion_patterns"]
        copied_files = []
        
        # Walk source directory
        for dirpath, _, filenames in os.walk(source_dir):
            for filename in filenames:
                full_src_path = Path(dirpath) / filename
                rel_path = full_src_path.relative_to(source_dir)
                rel_path_str = str(rel_path)
                
                # Check inclusion glob pattern matches
                included = False
                for pattern in inclusion_patterns:
                    if matches_glob_pattern(rel_path_str, pattern):
                        included = True
                        break
                        
                if not included:
                    continue
                    
                # Check prohibition pattern matches
                prohibited = False
                for pattern in prohibited_patterns:
                    if matches_glob_pattern(rel_path_str, pattern):
                        prohibited = True
                        break
                        
                if prohibited:
                    print(f" - [PROGRESS] Skipping prohibited file matching pattern: {rel_path_str}")
                    continue
                    
                # Copy file preserving subdirectories
                full_dest_path = context_dir / rel_path
                full_dest_path.parent.mkdir(parents=True, exist_ok=True)
                
                # If requirements.txt, strip hashes to allow cross-platform compiling (e.g. ARM64 Mac local vs AMD64 AWS)
                if rel_path_str.endswith("requirements.txt"):
                    with open(full_src_path, "r", encoding="utf-8") as f_in:
                        clean_reqs = strip_hashes_from_requirements(f_in.read())
                    with open(full_dest_path, "w", encoding="utf-8") as f_out:
                        f_out.write(clean_reqs)
                else:
                    shutil.copy2(full_src_path, full_dest_path)
                
                sha256 = calculate_sha256(full_dest_path)
                copied_files.append({
                    "path": rel_path_str,
                    "bytes": full_dest_path.stat().st_size,
                    "sha256": sha256
                })
                
        if service_id == "ad":
            # B20: copy pb/demo.proto to src/ad/pb/demo.proto so that any copy pattern (COPY . . or COPY src/ad/ ./)
            # places the protobuf definition where Gradle expects it, preventing NullPointerExceptions at build.
            proto_src = context_dir / "pb/demo.proto"
            proto_dest = context_dir / "src/ad/pb/demo.proto"
            if proto_src.exists():
                proto_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(proto_src, proto_dest)
                sha256 = calculate_sha256(proto_dest)
                copied_files.append({
                    "path": "src/ad/pb/demo.proto",
                    "bytes": proto_dest.stat().st_size,
                    "sha256": sha256
                })
                
        # Sort files lexicographically by path
        copied_files.sort(key=lambda x: x["path"])
        
        # 3. Create manifest.json
        # fixture_sha256 is aggregate checksum of sorted file list to ensure strict determinism
        hasher = hashlib.sha256()
        for f_entry in copied_files:
            hasher.update(f_entry["path"].encode())
            hasher.update(f_entry["sha256"].encode())
        aggregate_sha256 = hasher.hexdigest()
        
        manifest_data = {
            "schema_version": 1,
            "service": service_id,
            "source_commit": source_commit,
            "created_by_commit": project_commit,
            "files": copied_files,
            "fixture_sha256": aggregate_sha256
        }
        
        manifest_path = dest_dir / "manifest.json"
        with open(manifest_path, "w") as f:
            json.dump(manifest_data, f, indent=2)
            
        # 4. Create metadata.yaml (copy of services configuration card)
        metadata_path = dest_dir / "metadata.yaml"
        # Extract target service description
        service_meta = {
            "schema_version": 1,
            "service": service_id,
            "metadata": service_info
        }
        with open(metadata_path, "w") as f:
            yaml.dump(service_meta, f, default_flow_style=False)
            
        # 5. Create repository-context.txt (concatenated file tree representation)
        repository_context_lines = []
        for f_entry in copied_files:
            rel_path_str = f_entry["path"]
            file_abs_path = context_dir / rel_path_str
            
            # Skip binary files from prompt context
            if is_text_file(file_abs_path):
                repository_context_lines.append(f"--- BEGIN FILE: {rel_path_str} ---")
                with open(file_abs_path, "r", encoding="utf-8") as f_content:
                    repository_context_lines.append(f_content.read())
                repository_context_lines.append(f"--- END FILE: {rel_path_str} ---\n")
            else:
                repository_context_lines.append(f"--- BEGIN FILE: {rel_path_str} (binary) ---")
                repository_context_lines.append("[binary or non-UTF8 encoded resource omitted]")
                repository_context_lines.append(f"--- END FILE: {rel_path_str} ---\n")
                
        repository_context_text = "\n".join(repository_context_lines)
        repository_context_path = dest_dir / "repository-context.txt"
        with open(repository_context_path, "w", encoding="utf-8") as f:
            f.write(repository_context_text)
            
        print(f"[SUCCESS] Completed sanitized fixtures for {service_id}")
        print(f" - Sanitized files count: {len(copied_files)}")
        print(f" - Fixture checksum: {aggregate_sha256}")
        
    print("[SUCCESS] All sanitized service build fixtures generated successfully.")

if __name__ == "__main__":
    generate_fixtures()
