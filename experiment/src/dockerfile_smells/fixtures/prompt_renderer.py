import yaml  # type: ignore
from pathlib import Path
from jinja2 import Template

def get_repo_root():
    return Path(__file__).resolve().parent.parent.parent.parent.parent

def render_prompt(service_id, condition):
    """
    Renders the exact model-visible prompt for a service and condition.
    """
    root = get_repo_root()
    
    # 1. Load neutral task prompt (shared.txt)
    shared_prompt_path = root / "experiment/prompts/shared.txt"
    with open(shared_prompt_path, "r", encoding="utf-8") as f:
        shared_prompt = f.read().strip()
        
    # 2. Load service metadata task card
    metadata_yaml_path = root / f"experiment/fixtures/{service_id}/metadata.yaml"
    if not metadata_yaml_path.exists():
        raise FileNotFoundError(f"Fixture metadata missing at {metadata_yaml_path}. Run generate_fixtures first.")
        
    with open(metadata_yaml_path, "r", encoding="utf-8") as f:
        meta_data = yaml.safe_load(f)
        
    # Extract inner metadata fields
    meta_fields = meta_data["metadata"]
    
    # 3. Render metadata task card
    card_tmpl_path = root / "experiment/prompts/metadata-only/template.txt"
    with open(card_tmpl_path, "r", encoding="utf-8") as f:
        card_tmpl = Template(f.read())
    rendered_card = card_tmpl.render(**meta_fields)
    
    # Assembly: Shared Prompt + Card
    full_prompt = f"{shared_prompt}\n\n{rendered_card}"
    
    # 4. Handle repository-aware condition
    if condition == "repository-aware":
        repo_ctx_path = root / f"experiment/fixtures/{service_id}/repository-context.txt"
        with open(repo_ctx_path, "r", encoding="utf-8") as f:
            repo_context_text = f.read().strip()
            
        repo_tmpl_path = root / "experiment/prompts/repository-aware/template.txt"
        with open(repo_tmpl_path, "r", encoding="utf-8") as f:
            repo_tmpl = Template(f.read())
            
        rendered_repo = repo_tmpl.render(repository_context_text=repo_context_text)
        full_prompt = f"{full_prompt}\n\n{rendered_repo}"
        
    return full_prompt.strip()

if __name__ == "__main__":
    # Test rendering
    for s in ["ad", "payment", "recommendation"]:
        for cond in ["metadata-only", "repository-aware"]:
            prompt = render_prompt(s, cond)
            print(f"[SUCCESS] Successfully rendered prompt for {s} - {cond} (chars: {len(prompt)})")
