import re
from dockerfile_smells.smells.parser import parse_dockerfile

# Canonical ordered list of all smell IDs in the frozen catalog. Downstream
# modules (aggregation, applicability mask validation) import this list so
# the smell set is defined in exactly one place.
SMELL_IDS = [f"S{i:02d}" for i in range(1, 16)]

# ---------------------------------------------------------------------------
# Multi-stage resolution helpers
#
# A final stage declared as 'FROM <stage-name>' inherits the referenced
# stage's filesystem and image configuration (USER, HEALTHCHECK, CMD,
# ENTRYPOINT). Detectors that reason about the final runtime image must
# follow that ancestry chain instead of looking at the final stage alone.

def _stage_ancestry_chain(stages):
    """
    Resolves the final stage's FROM ancestry within the Dockerfile.
    Returns the chain of stages ancestor-first, ending with the final stage.
    Stages based directly on external images yield a single-element chain.
    """
    if not stages:
        return []
    name_to_index = {s.name.lower(): idx for idx, s in enumerate(stages) if s.name}
    chain = []
    idx = len(stages) - 1
    visited = set()
    while idx is not None and idx not in visited:
        visited.add(idx)
        stage = stages[idx]
        chain.append(stage)
        ref = stage.base_image.strip().lower()
        parent_idx = name_to_index.get(ref)
        # A stage can only reference an earlier stage
        idx = parent_idx if parent_idx is not None and parent_idx < idx else None
    chain.reverse()
    return chain

def _resolve_effective_base(stages):
    """Returns the external base image the final stage ultimately builds on."""
    chain = _stage_ancestry_chain(stages)
    return chain[0].base_image if chain else ""

def _effective_final_instructions(stages):
    """Instructions contributing to the final image, ancestor stages first."""
    insts = []
    for stage in _stage_ancestry_chain(stages):
        insts.extend(stage.instructions)
    return insts

def _split_image_reference(base):
    """
    Splits an image reference into (name, tag). Digests are ignored and the
    tag separator is only searched after the last '/' so registry hosts with
    ports (registry.example.com:5000/app) are not mistaken for tags.
    """
    ref = base.split("@", 1)[0]
    repo_part = ref.rsplit("/", 1)[-1]
    if ":" in repo_part:
        name, tag = repo_part.split(":", 1)
    else:
        name, tag = repo_part, ""
    return name, tag

def detect_s01_mutable_base_version(stages):
    """
    S01 - Mutable or unspecified base version.
    True if the effective final-stage base image (following multi-stage
    'FROM <stage>' references) uses 'latest', or has neither tag nor digest.
    'scratch' is a reserved, tagless virtual image and is exempt.
    """
    if not stages:
        return False
    base = _resolve_effective_base(stages).strip()
    
    # If no base image specified (unlikely but check)
    if not base:
        return True
        
    if base.lower() == "scratch":
        return False
        
    # Check if uses digest
    if "@sha256:" in base:
        return False
        
    # Check if tag is specified (only after the last '/')
    _, tag = _split_image_reference(base)
    if tag:
        return tag.lower() == "latest"
        
    return True

def detect_s02_root_runtime(stages):
    """
    S02 - Root runtime configuration.
    True if the final stage has no effective non-root USER instruction
    (including USER configuration inherited from referenced stages), or
    explicitly configures root (USER root, USER 0, USER root:root, ...).
    """
    if not stages:
        return False
    
    last_user = None
    for inst in _effective_final_instructions(stages):
        if inst.name == "USER":
            last_user = inst.args.strip()
            
    if not last_user:
        return True
        
    # Check the user part (before optional ':group') for root or numeric 0
    user_part = last_user.split(":", 1)[0].strip().lower()
    return user_part in ("root", "0")

def detect_s03_lock_not_used(stages, context_files=None):
    """
    S03 - Available dependency lock not used.
    True if package-lock.json/requirements.txt exists but the install script bypasses it.
    """
    if not stages:
        return False
    
    # Search for install commands in all RUN instructions
    for stage in stages:
        for inst in stage.instructions:
            if inst.name == "RUN":
                cmd = inst.args.lower()
                # Node bypass
                if "npm install" in cmd or "npm i " in cmd or "yarn install" in cmd:
                    if "npm ci" not in cmd and "yarn.lock" not in cmd:
                        return True
                # Python bypass
                if "pip install" in cmd and "-r " not in cmd:
                    return True
    return False

def detect_s04_shell_form(stages):
    """
    S04 - Shell-form startup instruction.
    True if the effective final CMD or the effective final ENTRYPOINT
    (whichever are present, including inherited ones) does not use JSON
    exec form (square brackets).
    """
    if not stages:
        return False
    
    last_cmd = None
    last_entrypoint = None
    for inst in _effective_final_instructions(stages):
        if inst.name == "CMD":
            last_cmd = inst
        elif inst.name == "ENTRYPOINT":
            last_entrypoint = inst
            
    for inst in (last_cmd, last_entrypoint):
        if inst is None:
            continue
        args = inst.args.strip()
        # Exec form must start with '[' and end with ']'
        if not (args.startswith("[") and args.endswith("]")):
            return True
            
    return False

_SECRET_NAME_RE = re.compile(r"(key|password|pass|secret|token|credential|auth|api_key|private)", re.IGNORECASE)
_VAR_ASSIGNMENT_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*)=")

def detect_s05_secrets_leaked(stages):
    """
    S05 - Secret-like value in image configuration.
    True if any ARG or ENV declares a secret-like variable name. Handles
    multi-variable ENV lines (ENV A=1 B=2) and the legacy space-separated
    form (ENV KEY value). ARG instructions before the first FROM are
    included via the parser preamble handling.
    """
    for stage in stages:
        for inst in stage.instructions:
            if inst.name in ["ARG", "ENV"]:
                args = inst.args.strip()
                if not args:
                    continue
                names = _VAR_ASSIGNMENT_RE.findall(args)
                if not names:
                    # Legacy syntax: 'ENV KEY value' or bare 'ARG NAME'
                    names = args.split()[:1]
                for name in names:
                    if _SECRET_NAME_RE.search(name):
                        return True
    return False

# A download is a curl/wget/fetch invocation followed by an http(s) URL in the
# same shell segment; installing curl/wget via a package manager is NOT a
# download. 'git fetch' is excluded.
_DOWNLOAD_USAGE_RE = re.compile(r"\b(?:curl|wget|(?<!git )fetch)\b[^&|;]*\bhttps?://")
_INTEGRITY_CHECK_RE = re.compile(r"(?:sha(?:1|224|256|384|512)sum|md5sum|gpg\b[^&|;]*--verify|--checksum\b)")

def detect_s06_unverified_downloads(stages):
    """
    S06 - Remote download without integrity verification.
    True if a RUN instruction downloads content from an http(s) URL via
    curl/wget/fetch and the same RUN layer performs no checksum or
    signature verification.
    """
    for stage in stages:
        for inst in stage.instructions:
            if inst.name == "RUN":
                cmd = inst.args.lower()
                if _DOWNLOAD_USAGE_RE.search(cmd) and not _INTEGRITY_CHECK_RE.search(cmd):
                    return True
    return False

def detect_s07_cache_retained(stages):
    """
    S07 - Package-manager cache retained.
    True if package cache is not cleared in the same RUN layer.
    """
    for stage in stages:
        for inst in stage.instructions:
            if inst.name == "RUN":
                cmd = inst.args.lower()
                # apt update without rm
                if "apt-get update" in cmd or "apt update" in cmd:
                    if "rm -rf /var/lib/apt/lists" not in cmd:
                        return True
                # apk add without --no-cache
                if "apk add" in cmd and "--no-cache" not in cmd and "rm -rf /var/cache/apk" not in cmd:
                    return True
                # pip install without --no-cache-dir or purge
                if "pip install" in cmd and "--no-cache-dir" not in cmd and "cache purge" not in cmd:
                    return True
    return False

# Compilers/build tools matched as whole tokens so runtime libraries such as
# 'libgcc' or tools like 'cmake'/'automake' do not trigger false positives.
_BUILD_TOOL_RE = re.compile(r"\b(?:gcc|clang|build-essential|make)\b|\bg\+\+")

def detect_s08_build_deps_retained(stages):
    """
    S08 - Build dependencies retained.
    True if development compilers/build tools are installed by RUN
    instructions contributing to the final runtime image (the final stage,
    including stages it references via 'FROM <stage>'). Builder stages that
    are not part of the final image ancestry are ignored.
    """
    if not stages:
        return False
        
    for inst in _effective_final_instructions(stages):
        if inst.name == "RUN":
            if _BUILD_TOOL_RE.search(inst.args.lower()):
                return True
    return False

def detect_s09_dev_deps_retained(stages):
    """
    S09 - Development dependencies retained.
    True if dev dependencies are installed in layers contributing to the
    final image (including stages referenced via 'FROM <stage>').
    """
    if not stages:
        return False
    
    for inst in _effective_final_instructions(stages):
        if inst.name == "RUN":
            cmd = inst.args.lower()
            # Node installation without any production/omit-dev flag
            if "npm install" in cmd or "npm ci" in cmd:
                if ("--only=production" not in cmd
                        and "--production" not in cmd
                        and "production" not in cmd
                        and "--omit=dev" not in cmd):
                    return True
            # Python dev requirements install
            if "requirements-dev.txt" in cmd or "dev-requirements.txt" in cmd:
                return True
    return False

def detect_s10_inefficient_ordering(stages):
    """
    S10 - Inefficient dependency-layer ordering.
    True if a broad directory COPY occurs before dependency installation.
    A broad copy is: COPY . ., COPY src/ ., COPY src ., or COPY <dir>/ .
    Targeted file copies (COPY src/app/package.json .) do NOT count as broad.
    Multi-stage COPY --from=... are also excluded.
    """
    for stage in stages:
        has_broad_copy = False
        for inst in stage.instructions:
            if inst.name == "COPY":
                tokens = inst.args.split()
                if not tokens:
                    continue
                # Skip multi-stage copies (COPY --from=...): they bring build
                # artifacts, not the source tree
                if any(t.startswith("--from") for t in tokens):
                    continue
                # Ignore option flags (--chown, --chmod, --link, ...) and
                # inspect the first actual source argument
                sources = [t for t in tokens if not t.startswith("--")]
                if not sources:
                    continue
                first_src = sources[0]
                # Broad if: exactly ".", ends with "/", or bare name (no "/" and no ".")
                is_broad = (
                    first_src == "."
                    or first_src.endswith("/")
                    or ("/" not in first_src and "." not in first_src)
                )
                if is_broad:
                    has_broad_copy = True
            elif inst.name == "RUN" and has_broad_copy:
                cmd = inst.args.lower()
                if any(install in cmd for install in [
                    "npm install", "npm ci", "pip install",
                    "gradlew build", "gradlew installdist"
                ]):
                    return True
    return False

def detect_s11_unsafe_add(stages):
    """
    S11 - Unsafe remote ADD.
    True if an ADD instruction has a remote HTTP/HTTPS source, regardless of
    option flags (--chown, --checksum, ...) preceding the source arguments.
    """
    for stage in stages:
        for inst in stage.instructions:
            if inst.name == "ADD":
                tokens = [t for t in inst.args.split() if not t.startswith("--")]
                # The last token is the destination; all prior tokens are sources
                sources = tokens[:-1] if len(tokens) >= 2 else tokens
                if any(t.startswith(("http://", "https://")) for t in sources):
                    return True
    return False

def detect_s12_secrets_copied(stages):
    """
    S12 - Credential or private configuration copied.
    True if COPY or ADD references private keys, credentials, etc.
    """
    secret_file_patterns = re.compile(r"(\.key|id_rsa|id_dsa|\.pem|credentials\.json|service-account\.json)", re.IGNORECASE)
    for stage in stages:
        for inst in stage.instructions:
            if inst.name in ["COPY", "ADD"]:
                args = inst.args.strip()
                if secret_file_patterns.search(args):
                    return True
    return False

# ---------------------------------------------------------------------------
# Heavyweight base image families (OS-level images)
_HEAVYWEIGHT_OS = frozenset({
    "ubuntu", "debian", "centos", "fedora", "amazonlinux",
    "oraclelinux", "rockylinux", "almalinux", "rhel", "opensuse",
})
# Language runtime images that need a -slim / -alpine / -distroless qualifier
_HEAVYWEIGHT_RUNTIME = frozenset({
    "node", "python", "ruby", "php", "golang",
})
# Java runtime images where a -jdk tag in the runtime stage is wasteful
_JAVA_RUNTIMES = frozenset({
    "eclipse-temurin", "openjdk", "amazoncorretto", "liberica", "sapmachine",
})
_MINIMAL_QUALIFIERS = ("slim", "alpine", "distroless", "jre")

def detect_s13_heavyweight_base(stages):
    """
    S13 - Heavyweight base image in runtime stage.
    True if the effective final-stage base image (following multi-stage
    'FROM <stage>' references, ignoring digests) is a generic OS image
    (ubuntu, debian, …), a language-runtime image without a minimal
    qualifier (-slim, -alpine, -jre, -distroless), or a Java image with a
    full JDK tag in the runtime stage.
    """
    if not stages:
        return False
    base = _resolve_effective_base(stages).lower().strip()

    if not base or base == "scratch":
        return False

    # Strip registry prefix and digest (docker.io/library/node:22@sha256:... -> node, 22)
    name, tag = _split_image_reference(base)

    # Generic heavyweight OS images are always a smell in the runtime stage
    if name in _HEAVYWEIGHT_OS:
        return True

    # Language runtimes without a minimal-image qualifier in the tag
    if name in _HEAVYWEIGHT_RUNTIME:
        if not any(q in tag for q in _MINIMAL_QUALIFIERS):
            return True

    # Java runtimes: using the full JDK (not JRE) in the runtime stage is wasteful
    if name in _JAVA_RUNTIMES:
        if "jdk" in tag and "jre" not in tag:
            return True

    return False


def detect_s14_no_healthcheck(stages):
    """
    S14 - No HEALTHCHECK instruction.
    True if the effective final stage (including configuration inherited
    from referenced stages) has no HEALTHCHECK, or the last effective
    HEALTHCHECK is NONE (Docker last-wins semantics).
    Containers without a health check cannot be properly monitored by
    orchestrators and are harder to operate reliably.
    """
    if not stages:
        return False

    last_healthcheck = None
    for inst in _effective_final_instructions(stages):
        if inst.name == "HEALTHCHECK":
            last_healthcheck = inst

    if last_healthcheck is None:
        return True  # No HEALTHCHECK at all

    # Docker applies the last HEALTHCHECK; NONE explicitly disables checking
    return last_healthcheck.args.strip().upper() == "NONE"


def detect_s15_numeric_uid(stages):
    """
    S15 - Hardcoded numeric UID in USER instruction.
    True if the last effective USER of the final stage (Docker last-wins
    semantics, including inherited configuration) is a non-zero numeric UID.
    Numeric UIDs break environments that assign random UIDs at runtime
    (e.g. OpenShift) because filesystem permissions won't match.
    Root (UID 0) is separately covered by S02.
    """
    if not stages:
        return False

    last_user = None
    for inst in _effective_final_instructions(stages):
        if inst.name == "USER":
            last_user = inst.args.strip()

    if not last_user:
        return False

    # Handle optional user:group format
    user_part = last_user.split(":", 1)[0]
    try:
        return int(user_part) != 0  # UID 0 is root — already flagged by S02
    except ValueError:
        return False  # Named user — not a numeric UID smell


_DETECTORS = {
    "S01": detect_s01_mutable_base_version,
    "S02": detect_s02_root_runtime,
    "S03": detect_s03_lock_not_used,
    "S04": detect_s04_shell_form,
    "S05": detect_s05_secrets_leaked,
    "S06": detect_s06_unverified_downloads,
    "S07": detect_s07_cache_retained,
    "S08": detect_s08_build_deps_retained,
    "S09": detect_s09_dev_deps_retained,
    "S10": detect_s10_inefficient_ordering,
    "S11": detect_s11_unsafe_add,
    "S12": detect_s12_secrets_copied,
    "S13": detect_s13_heavyweight_base,
    "S14": detect_s14_no_healthcheck,
    "S15": detect_s15_numeric_uid,
}

def evaluate_smells(dockerfile_content, not_applicable_smells=None):
    """
    Evaluates the 15 custom smells over parsed Dockerfile content and
    computes the pre-registered primary metric (research plan section 24):

        applicable smell prevalence =
        number of applicable smell categories present /
        number of applicable and evaluable categories

    Per-smell values are True (present), False (absent), or None
    (not applicable). Smells listed in not_applicable_smells - the frozen
    per-service applicability mask (ADR 011, services.yaml) - are recorded
    as None and excluded from both the numerator and the denominator.
    Without a mask, all smells in the catalog are applicable.
    """
    stages = parse_dockerfile(dockerfile_content)
    
    not_applicable = frozenset(not_applicable_smells or ())
    unknown_ids = not_applicable - set(SMELL_IDS)
    if unknown_ids:
        raise ValueError(
            f"Unknown smell IDs in applicability mask: {sorted(unknown_ids)}"
        )
    
    results = {}
    for s_id in SMELL_IDS:
        # Not-applicable smells are not evaluated: their detector output
        # would be meaningless for the service's ecosystem
        results[s_id] = None if s_id in not_applicable else _DETECTORS[s_id](stages)
    
    # Calculate aggregate smell prevalence over applicable categories only
    applicable_count = sum(1 for v in results.values() if v is not None)
    present_count = sum(1 for v in results.values() if v is True)
    
    prevalence = present_count / applicable_count if applicable_count > 0 else 0.0
    
    return {
        "smells": results,
        "metrics": {
            "applicable_smells": applicable_count,
            "present_smells": present_count,
            "not_applicable_smells": sorted(not_applicable),
            "prevalence": prevalence
        }
    }
