import os
import re
import sys
from pathlib import Path

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def run_leak_scanner():
    print("==================================================")
    print("   Dockerfile Study - Secret Leak Scanner           ")
    print("==================================================")
    print("[PROGRESS] Scanning files and logs for API key prefixes or secret leakages...")
    
    root = get_repo_root()
    
    # 1. Define sensitive patterns
    leak_patterns = {
        "OpenAI Key": re.compile(r"sk-[a-zA-Z0-9]{20,}", re.IGNORECASE),
        "Anthropic Key": re.compile(r"sk-ant-[a-zA-Z0-9_-]{40,}", re.IGNORECASE),
        "Generic Secret": re.compile(r"(password|api_key|secret_key|private_key)\s*[:=]\s*['\"][a-zA-Z0-9_-]{10,}['\"]", re.IGNORECASE),
        "AWS Secret Key": re.compile(r"AWS_SECRET_ACCESS_KEY\s*[:=]\s*.*", re.IGNORECASE)
    }
    
    findings = []
    
    # Files and folders to scan
    scan_dirs = [
        root / "experiment/results/raw",
        root / "experiment/src",
        root / "experiment/tests",
        root / "latex/generated"
    ]
    
    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
            
        for dirpath, _, filenames in os.walk(scan_dir):
            for filename in filenames:
                file_path = Path(dirpath) / filename
                
                # Skip binary files or lock files
                if filename.endswith((".parquet", ".pdf", ".png", ".jpg", ".lock", ".lock.hcl", ".lock.json")):
                    continue
                    
                try:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        
                    for label, pattern in leak_patterns.items():
                        matches = list(pattern.finditer(content))
                        if matches:
                            rel_path = file_path.relative_to(root)
                            for match in matches:
                                findings.append(f"[{label}] Found potential leakage in {rel_path}: {match.group(0)[:15]}...")
                except Exception as e:
                    print(f" - [PROGRESS] Failed to scan file {file_path}: {e}")
                    
    if findings:
        print("\n[FAILURE] Potential secret leakage detected! Publication is blocked:")
        for find in findings:
            print(f"  - {find}")
        sys.exit(1)
    else:
        print("\n[SUCCESS] Secret leak scan completed successfully. No credentials detected.")
        sys.exit(0)

if __name__ == "__main__":
    run_leak_scanner()
