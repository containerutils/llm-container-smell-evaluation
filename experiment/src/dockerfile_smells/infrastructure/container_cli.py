import shutil

def get_container_cli():
    """
    Returns the active container CLI executable name ('podman' or 'docker').
    Natively supports both Docker and Podman environments.
    """
    if shutil.which("podman"):
        return "podman"
    return "docker"

def get_compose_cmd(project_name=None, compose_file=None):
    """
    Returns the base Compose command array (e.g. ['docker', 'compose'] or ['podman', 'compose']).
    Natively resolves multi-platform container compose execution structures.
    """
    cli = get_container_cli()
    cmd = [cli, "compose"]
    
    if project_name:
        cmd += ["--project-name", project_name]
    if compose_file:
        cmd += ["--file", str(compose_file)]
        
    return cmd
