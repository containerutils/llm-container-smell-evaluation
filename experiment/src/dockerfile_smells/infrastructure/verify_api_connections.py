import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dockerfile_smells.generation.adapters import (
    OpenAIAdapter,
    AnthropicAdapter,
    GoogleAdapter,
    MoonshotAdapter
)

def run_real_api_diagnostics():
    print("==================================================")
    print("  Dockerfile Smells Study - Live API Diagnostics  ")
    print("==================================================")
    
    root = Path(__file__).resolve().parent.parent.parent.parent.parent
    secrets_path = root / ".env.secrets"
    
    if not secrets_path.exists():
        print(f"[FAILURE] Local secrets file {secrets_path} does not exist!")
        print(" -> Please copy '.env.secrets.example' to '.env.secrets' and fill in your keys first.")
        sys.exit(1)
        
    print(f"[PROGRESS] Loading secure API keys from {secrets_path}...")
    load_dotenv(dotenv_path=str(secrets_path))
    
    # Retrieve environment variables
    openai_key = os.environ.get("OPENAI_API_KEY")
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
    google_key = os.environ.get("GEMINI_API_KEY")
    moonshot_key = os.environ.get("MOONSHOT_API_KEY")
    
    # Simple test prompt
    prompt = "Create a minimal Dockerfile that runs alpine:latest. Return only the Dockerfile code fenced in markdown."
    
    # 1. Test OpenAI
    print("\n[PROGRESS] [1/4] Testing OpenAI (gpt-5.5)...")
    if not openai_key:
        print(" - [PROGRESS] Skipping OpenAI check (key missing from .env.secrets)")
    else:
        try:
            adapter = OpenAIAdapter("gpt-5.5", api_key=openai_key)
            res = adapter.generate(prompt)
            print(f" - [SUCCESS] OpenAI responded successfully. Cost: ${res['cost_usd']:.6f}")
            print(f"   Extracted SUT content:\n{res['extracted_dockerfile']}")
        except Exception as e:
            print(f" - [FAILURE] OpenAI connection failed: {e}")
            
    # 2. Test Anthropic
    print("\n[PROGRESS] [2/4] Testing Anthropic (claude-sonnet-5)...")
    if not anthropic_key:
        print(" - [PROGRESS] Skipping Anthropic check (key missing from .env.secrets)")
    else:
        try:
            adapter = AnthropicAdapter("claude-sonnet-5", api_key=anthropic_key)
            res = adapter.generate(prompt)
            print(f" - [SUCCESS] Anthropic responded successfully. Cost: ${res['cost_usd']:.6f}")
            print(f"   Extracted SUT content:\n{res['extracted_dockerfile']}")
        except Exception as e:
            print(f" - [FAILURE] Anthropic connection failed: {e}")
            
    # 3. Test Google
    print("\n[PROGRESS] [3/4] Testing Google Gemini (gemini-3.5-flash)...")
    if not google_key:
        print(" - [PROGRESS] Skipping Google Gemini check (key missing from .env.secrets)")
    else:
        import concurrent.futures
        
        def call_gemini(model_name):
            adapter = GoogleAdapter(model_name, api_key=google_key)
            return adapter.generate(prompt)
            
        # Execute Google call inside a thread pool with a strict 8-second timeout
        # to prevent gRPC transport from hanging indefinitely on unsupported endpoints
        try:
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(call_gemini, "gemini-3.5-flash")
                res = future.result(timeout=8)
            print(f" - [SUCCESS] Google Gemini (gemini-3.5-flash) responded successfully. Cost: ${res['cost_usd']:.6f}")
            print(f"   Extracted SUT content:\n{res['extracted_dockerfile']}")
        except concurrent.futures.TimeoutError:
            print(" - [FAILURE] Google Gemini (gemini-3.5-flash) connection timed out after 8 seconds (likely unsupported/preview on this key).")
            print("   -> Attempting fallback test with universally-supported 'gemini-1.5-flash'...")
            try:
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(call_gemini, "gemini-1.5-flash")
                    res = future.result(timeout=10)
                print(f"   - [SUCCESS] Fallback Gemini (gemini-1.5-flash) responded successfully. Cost: ${res['cost_usd']:.6f}")
                print(f"     Extracted SUT content:\n{res['extracted_dockerfile']}")
            except Exception as fe:
                print(f"   - [FAILURE] Fallback Gemini (gemini-1.5-flash) also failed: {fe}")
        except Exception as e:
            print(f" - [FAILURE] Google Gemini (gemini-3.5-flash) connection failed: {e}")
            
    # 4. Test Moonshot Kimi
    print("\n[PROGRESS] [4/4] Testing Moonshot Kimi (kimi-k3)...")
    if not moonshot_key:
        print(" - [PROGRESS] Skipping Moonshot Kimi check (key missing from .env.secrets)")
    else:
        try:
            adapter = MoonshotAdapter("kimi-k3", api_key=moonshot_key)
            res = adapter.generate(prompt)
            print(f" - [SUCCESS] Moonshot Kimi responded successfully. Cost: ${res['cost_usd']:.6f}")
            print(f"   Extracted SUT content:\n{res['extracted_dockerfile']}")
        except Exception as e:
            print(f" - [FAILURE] Moonshot Kimi connection failed: {e}")
            
    print("\n==================================================")
    print("      Live API Diagnostics Run Completed          ")
    print("==================================================")

if __name__ == "__main__":
    run_real_api_diagnostics()
