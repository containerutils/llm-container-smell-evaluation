import os
import sys
import subprocess
from pathlib import Path

def test_plot_script_imports_without_pythonpath():
    root = Path(__file__).resolve().parent.parent.parent.parent
    plot_script = root / "experiment/src/dockerfile_smells/analysis/plot.py"
    
    assert plot_script.exists(), "plot.py does not exist"
    
    env = os.environ.copy()
    if "PYTHONPATH" in env:
        del env["PYTHONPATH"]
        
    # We run the script in a subprocess with PYTHONPATH deleted/cleared
    res = subprocess.run(
        [sys.executable, str(plot_script)],
        cwd=str(root / "experiment"),
        capture_output=True,
        text=True,
        env=env
    )
    
    # Ensure there is no ModuleNotFoundError in stderr
    assert "ModuleNotFoundError" not in res.stderr, f"ModuleNotFoundError found in stderr: {res.stderr}"
