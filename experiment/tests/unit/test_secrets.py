import os
from dockerfile_smells.infrastructure.gate_evaluation import run_evaluation_gate

def test_evaluation_gate_blocks_on_env_var():
    # Set a prohibited environment variable and verify the gate exits with 1
    os.environ["OPENAI_API_KEY"] = "sk-fake-key-value-for-testing"
    
    try:
        import pytest
        with pytest.raises(SystemExit) as exc_info:
            run_evaluation_gate()
        assert exc_info.value.code == 1
    finally:
        # Clean up environment variable
        del os.environ["OPENAI_API_KEY"]

def test_evaluation_gate_blocks_on_env_file():
    # Create a dummy .env file and verify the gate blocks
    with open(".env", "w") as f:
        f.write("MOCK_KEY=val")
        
    try:
        import pytest
        with pytest.raises(SystemExit) as exc_info:
            run_evaluation_gate()
        assert exc_info.value.code == 1
    finally:
        # Clean up
        if os.path.exists(".env"):
            os.remove(".env")
