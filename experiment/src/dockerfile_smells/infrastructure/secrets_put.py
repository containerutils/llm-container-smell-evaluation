import getpass
import sys
import boto3  # type: ignore

def put_secret_parameters():
    print("==================================================")
    print("Dockerfile Smells Study - Secure API Keys Setup   ")
    print("==================================================")
    print("[PROGRESS] Please enter your provider API keys. Input will be hidden and not echoed.")
    
    # 1. Secure getpass inputs
    openai_key = getpass.getpass("Enter OpenAI API Key (or press Enter to skip): ").strip()
    anthropic_key = getpass.getpass("Enter Anthropic API Key (or press Enter to skip): ").strip()
    google_key = getpass.getpass("Enter Google API Key (or press Enter to skip): ").strip()
    moonshot_key = getpass.getpass("Enter Moonshot API Key (or press Enter to skip): ").strip()
    
    # 2. Connect to SSM Parameter Store
    try:
        ssm = boto3.client("ssm")
    except Exception as e:
        print(f"[FAILURE] Failed to initialize AWS SSM client: {e}. Ensure AWS credentials are configured.")
        sys.exit(1)
        
    experiment_id = "dockerfile-smells-study"
    
    secrets = {
        "openai": openai_key,
        "anthropic": anthropic_key,
        "google": google_key,
        "moonshot": moonshot_key
    }
    
    uploaded_count = 0
    for name, value in secrets.items():
        if not value:
            print(f" - [PROGRESS] Skipping empty key for: {name}")
            continue
            
        parameter_path = f"/dockerfile-study/{experiment_id}/{name}"
        print(f"[PROGRESS] Uploading SecureString parameter to {parameter_path}...")
        
        try:
            ssm.put_parameter(
                Name=parameter_path,
                Value=value,
                Type="SecureString",
                Overwrite=True
            )
            print(f" - [SUCCESS] Uploaded {name} key successfully.")
            uploaded_count += 1
        except Exception as e:
            print(f"[FAILURE] Failed to write parameter {parameter_path}: {e}")
            sys.exit(1)
            
    print(f"\n[SUCCESS] Direct secure key upload completed. Uploaded: {uploaded_count} keys.")

if __name__ == "__main__":
    put_secret_parameters()
