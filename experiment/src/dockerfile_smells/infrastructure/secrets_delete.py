import sys
import boto3  # type: ignore

def delete_secret_parameters():
    print("==================================================")
    print("Dockerfile Smells Study - Secure Keys Destruction ")
    print("==================================================")
    
    try:
        ssm = boto3.client("ssm")
    except Exception as e:
        print(f"[FAILURE] Failed to initialize AWS SSM client: {e}")
        sys.exit(1)
        
    experiment_id = "dockerfile-smells-study"
    
    providers = ["openai", "anthropic", "google", "moonshot"]
    deleted_count = 0
    
    for name in providers:
        parameter_path = f"/dockerfile-study/{experiment_id}/{name}"
        print(f"[PROGRESS] Deleting SecureString parameter {parameter_path} from Parameter Store...")
        
        try:
            ssm.delete_parameter(Name=parameter_path)
            print(f" - [SUCCESS] Deleted {name} key successfully.")
            deleted_count += 1
        except ssm.exceptions.ParameterNotFound:
            print(f" - [PROGRESS] Parameter {parameter_path} did not exist or was already deleted.")
        except Exception as e:
            print(f"[FAILURE] Failed to delete parameter {parameter_path}: {e}")
            sys.exit(1)
            
    print(f"\n[SUCCESS] Parameter Store destruction complete. Deleted: {deleted_count} parameters.")

if __name__ == "__main__":
    delete_secret_parameters()
