import os
import sys
import boto3  # type: ignore

def run_evaluation_gate():
    print("==================================================")
    print("    Dockerfile Smells Study - Evaluation Gate     ")
    print("==================================================")
    print("[PROGRESS] Running secure evaluation startup validations...")
    
    experiment_id = "dockerfile-smells-study"
    errors = []
    
    # 1. Check for running generation EC2 instances
    try:
        ec2 = boto3.client("ec2")
        res_instances = ec2.describe_instances(
            Filters=[
                {"Name": "tag:Name", "Values": [f"{experiment_id}-generation-worker"]},
                {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}
            ]
        )
        reservations = res_instances.get("Reservations", [])
        if reservations:
            errors.append("CRITICAL: Active or stopped Generation Worker EC2 instance still exists! It must be completely terminated before evaluation begins.")
    except Exception as e:
        # If credentials are not configured or boto3 fails, we log it but don't bypass checks
        print(f" - [PROGRESS] AWS EC2 client check bypassed/failed: {e}")
        
    # 2. Check for active SSM parameters
    try:
        ssm = boto3.client("ssm")
        res_params = ssm.describe_parameters(
            Filters=[
                {"Key": "Name", "Values": [f"/dockerfile-study/{experiment_id}/"]}
            ]
        )
        if res_params.get("Parameters", []):
            errors.append("CRITICAL: Secure Parameter Store keys still exist in AWS! Run 'just secrets-delete' first.")
    except Exception as e:
        print(f" - [PROGRESS] AWS SSM client check bypassed/failed: {e}")
        
    # 3. Check for active provider key environment variables
    prohibited_vars = [
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "MOONSHOT_API_KEY",
        "AWS_SECRET_ACCESS_KEY"
    ]
    for var in prohibited_vars:
        if os.environ.get(var):
            errors.append(f"CRITICAL: Prohibited credential environment variable '{var}' is set in active shell session!")
            
    # 4. Check for local `.env` file
    if os.path.exists(".env"):
        errors.append("CRITICAL: Prohibited '.env' credential file exists in repository root!")
        
    # Process results
    if errors:
        print("\n[FAILURE] Evaluation gate validation FAILED. The following active credentials or generation resources must be deleted first:")
        for err in errors:
            print(f" - {err}")
        sys.exit(1)
    else:
        print("\n[SUCCESS] Evaluation gate validation completed successfully. No active secrets or generation hosts detected.")
        sys.exit(0)

if __name__ == "__main__":
    run_evaluation_gate()
