from pathlib import Path

def get_repo_root():
    # File is in experiment/tests/integration/test_repository_layout.py
    # Root is four levels up
    return Path(__file__).resolve().parent.parent.parent.parent

def test_required_paths_exist():
    root = get_repo_root()
    required_paths = [
        "README.md",
        "justfile",
        "experiment/protocol/deviations.md",
        "data/audit/audit-labels.csv",
    ]
    for rel_path in required_paths:
        abs_path = root / rel_path
        assert abs_path.exists(), f"Required path missing: {rel_path}"

def test_forbidden_typos_do_not_exist():
    root = get_repo_root()
    forbidden_paths = [
        "latex/temlates",
        "reserach-execution-plan.md",
    ]
    for rel_path in forbidden_paths:
        abs_path = root / rel_path
        assert not abs_path.exists(), f"Forbidden typo path exists: {rel_path}"
