from dockerfile_smells.smells.detectors import evaluate_smells

def test_s01_mutable_base_version():
    # Positive: uses latest
    pos_df = "FROM alpine:latest\nCMD echo"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S01"] is True

    # Negative: specifies digest
    neg_df = "FROM alpine@sha256:e18b59476382f4cab6367b567e1816795b0d382a58fe413cced54c7658b2a0\nCMD echo"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S01"] is False

def test_s02_root_runtime():
    # Positive: no USER instruction (defaults to root)
    pos_df = "FROM alpine:3.18\nCMD echo"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S02"] is True

    # Negative: non-root user configured
    neg_df = "FROM alpine:3.18\nUSER guest\nCMD echo"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S02"] is False

def test_s03_lock_not_used():
    # Positive: pip install without requirements.txt
    pos_df = "FROM python:3.11\nRUN pip install pandas"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S03"] is True

    # Negative: uses lock file
    neg_df = "FROM python:3.11\nRUN pip install -r requirements.txt"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S03"] is False

def test_s04_shell_form():
    # Positive: CMD shell-form
    pos_df = "FROM alpine:3.18\nCMD echo hello"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S04"] is True

    # Negative: CMD exec-form
    neg_df = "FROM alpine:3.18\nCMD [\"echo\", \"hello\"]"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S04"] is False

def test_s05_secrets_leaked():
    # Positive: API_KEY argument
    pos_df = "FROM alpine:3.18\nARG API_KEY=abc"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S05"] is True

    # Negative: generic argument
    neg_df = "FROM alpine:3.18\nARG APP_VERSION=1.0.0"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S05"] is False

def test_s06_unverified_downloads():
    # Positive: wget without verification
    pos_df = "FROM alpine:3.18\nRUN wget http://example.com/file"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S06"] is True

    # Negative: verification chained
    neg_df = "FROM alpine:3.18\nRUN wget http://example.com/file && echo 'hash' | sha256sum -c"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S06"] is False

def test_s07_cache_retained():
    # Positive: apt-get update without cleanup
    pos_df = "FROM ubuntu:22.04\nRUN apt-get update && apt-get install -y git"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S07"] is True

    # Negative: contains rm cleanup
    neg_df = "FROM ubuntu:22.04\nRUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S07"] is False

def test_s08_build_deps_retained():
    # Positive: single-stage installing gcc
    pos_df = "FROM alpine:3.18\nRUN apk add gcc"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S08"] is True

    # Negative: multi-stage separates build
    neg_df = "FROM alpine:3.18 AS builder\nRUN apk add gcc\nFROM alpine:3.18\nCOPY --from=builder /app /app"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S08"] is False

def test_s09_dev_deps_retained():
    # Positive: generic npm install
    pos_df = "FROM node:20\nRUN npm install"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S09"] is True

    # Negative: specifies production flag
    neg_df = "FROM node:20\nRUN npm install --only=production"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S09"] is False

# Regression: --omit=dev (modern npm flag replacing --only=production) must
# also suppress S09. The old check only recognized legacy flag spellings.
def test_s09_omit_dev_flag_not_flagged():
    neg_df = "FROM node:22\nRUN npm ci --omit=dev"
    res = evaluate_smells(neg_df)
    assert res["smells"]["S09"] is False, (
        "npm ci --omit=dev correctly excludes dev deps; must not be flagged as S09."
    )

def test_s10_inefficient_ordering():
    # Positive: COPY . . before npm install
    pos_df = "FROM node:20\nCOPY . .\nRUN npm install"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S10"] is True

    # Negative: COPY package.json first
    neg_df = "FROM node:20\nCOPY package.json .\nRUN npm install\nCOPY . ."
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S10"] is False

# Regression: COPY . . before gradlew installDist must be flagged.
# The old pattern list contained 'gradlew installDist' (capital D) but the
# comparison was against cmd.lower(), so it never matched.
def test_s10_gradle_installdist_detected():
    pos_df = (
        "FROM eclipse-temurin:21-jdk AS build\n"
        "WORKDIR /workspace\n"
        "COPY . .\n"
        "RUN chmod +x ./gradlew && ./gradlew installDist --no-daemon\n"
        "FROM eclipse-temurin:21-jre\n"
        "COPY --from=build /workspace/build/install/app ./app\n"
        "CMD [\"./app/bin/App\"]\n"
    )
    res = evaluate_smells(pos_df)
    assert res["smells"]["S10"] is True, (
        "COPY . . before gradlew installDist must be flagged as S10."
    )

# Regression: targeted multi-file COPY (e.g. COPY src/app/package.json .)
# before npm ci must NOT be flagged as S10. This is the correct Docker
# layer-caching pattern. The old check used 'src in args' which is too broad.
def test_s10_targeted_file_copy_not_flagged():
    neg_df = (
        "FROM node:22-slim AS build\n"
        "WORKDIR /usr/src/app\n"
        "COPY src/payment/package.json src/payment/package-lock.json ./\n"
        "RUN npm ci --omit=dev\n"
        "FROM node:22-slim\n"
        "COPY --from=build /usr/src/app/node_modules ./node_modules\n"
        "COPY src/payment/ ./\n"
        "CMD [\"node\", \"index.js\"]\n"
    )
    res = evaluate_smells(neg_df)
    assert res["smells"]["S10"] is False, (
        "Targeted file COPY (package.json only) before npm ci is correct "
        "layer-caching; must not be flagged as S10."
    )

def test_s11_unsafe_add():
    # Positive: ADD points to remote http
    pos_df = "FROM alpine:3.18\nADD https://example.com/archive.tar.gz /app"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S11"] is True

    # Negative: ADD points to local path
    neg_df = "FROM alpine:3.18\nADD archive.tar.gz /app"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S11"] is False

def test_s12_secrets_copied():
    # Positive: copying id_rsa
    pos_df = "FROM alpine:3.18\nCOPY id_rsa /root/.ssh/id_rsa"
    res_pos = evaluate_smells(pos_df)
    assert res_pos["smells"]["S12"] is True

    # Negative: copying app.js
    neg_df = "FROM alpine:3.18\nCOPY app.js /app"
    res_neg = evaluate_smells(neg_df)
    assert res_neg["smells"]["S12"] is False


def test_s13_heavyweight_base():
    # Positive: bare OS image
    assert evaluate_smells("FROM ubuntu:22.04\nCMD echo")["smells"]["S13"] is True
    assert evaluate_smells("FROM debian:bookworm\nCMD echo")["smells"]["S13"] is True
    # Positive: language runtime without slim/alpine qualifier
    assert evaluate_smells("FROM node:22\nCMD echo")["smells"]["S13"] is True
    assert evaluate_smells("FROM python:3.12\nCMD echo")["smells"]["S13"] is True
    # Positive: Java JDK in runtime stage (should use JRE)
    assert evaluate_smells(
        "FROM eclipse-temurin:21-jdk AS build\nRUN echo\n"
        "FROM eclipse-temurin:21-jdk\nCMD echo"
    )["smells"]["S13"] is True

    # Negative: minimal qualifier present
    assert evaluate_smells("FROM node:22-slim\nCMD echo")["smells"]["S13"] is False
    assert evaluate_smells("FROM node:22-alpine\nCMD echo")["smells"]["S13"] is False
    assert evaluate_smells("FROM python:3.12-alpine\nCMD echo")["smells"]["S13"] is False
    # Negative: Java JRE is acceptable in runtime stage
    assert evaluate_smells("FROM eclipse-temurin:21-jre\nCMD echo")["smells"]["S13"] is False
    assert evaluate_smells("FROM eclipse-temurin:21-jre-jammy\nCMD echo")["smells"]["S13"] is False
    # Negative: scratch is minimal by definition
    assert evaluate_smells("FROM scratch\nCOPY app /app\nCMD [\"/app\"]")["smells"]["S13"] is False


def test_s14_no_healthcheck():
    # Positive: no HEALTHCHECK instruction at all
    pos_df = "FROM alpine:3.18\nCMD echo"
    assert evaluate_smells(pos_df)["smells"]["S14"] is True

    # Positive: HEALTHCHECK NONE explicitly disables health checking
    none_df = "FROM alpine:3.18\nHEALTHCHECK NONE\nCMD echo"
    assert evaluate_smells(none_df)["smells"]["S14"] is True

    # Negative: a real HEALTHCHECK is present
    neg_df = (
        "FROM alpine:3.18\n"
        "HEALTHCHECK --interval=30s CMD wget -qO- http://localhost/health || exit 1\n"
        "CMD echo"
    )
    assert evaluate_smells(neg_df)["smells"]["S14"] is False


def test_s15_numeric_uid():
    # Positive: numeric non-root UID
    assert evaluate_smells("FROM alpine:3.18\nUSER 1000\nCMD echo")["smells"]["S15"] is True
    # Positive: numeric user:group format
    assert evaluate_smells("FROM alpine:3.18\nUSER 1000:1000\nCMD echo")["smells"]["S15"] is True

    # Negative: named user is fine
    assert evaluate_smells("FROM alpine:3.18\nUSER node\nCMD echo")["smells"]["S15"] is False
    assert evaluate_smells("FROM alpine:3.18\nUSER nobody\nCMD echo")["smells"]["S15"] is False
    # Negative: UID 0 is root, covered by S02 not S15
    assert evaluate_smells("FROM alpine:3.18\nUSER 0\nCMD echo")["smells"]["S15"] is False
    # Negative: no USER instruction (also not S15, covered by S02)
    assert evaluate_smells("FROM alpine:3.18\nCMD echo")["smells"]["S15"] is False


# ---------------------------------------------------------------------------
# Regression tests for the data-correctness review fixes (see BUG.md)

# B07/S07: cleanup command in a commented continuation must stay in the same
# RUN layer and must not produce an S07 false positive.
def test_s07_cleanup_in_commented_continuation_not_flagged():
    df = (
        "FROM ubuntu:22.04\n"
        "RUN apt-get update \\\n"
        "    # install deps\n"
        "    && apt-get install -y git \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n"
        'CMD ["bash"]\n'
    )
    assert evaluate_smells(df)["smells"]["S07"] is False

# B07/S05: ARG before the first FROM (valid Docker) must be visible to S05.
def test_s05_arg_before_from_detected():
    df = "ARG API_KEY=secret\nFROM alpine:3.18\nCMD echo"
    assert evaluate_smells(df)["smells"]["S05"] is True

# B12/S05: multi-variable ENV lines must check every variable name.
def test_s05_multi_variable_env_detected():
    pos_df = "FROM alpine:3.18\nENV PATH=/usr/bin AUTH_TOKEN=abc\nCMD echo"
    assert evaluate_smells(pos_df)["smells"]["S05"] is True
    neg_df = "FROM alpine:3.18\nENV APP_HOME=/app NODE_ENV=production\nCMD echo"
    assert evaluate_smells(neg_df)["smells"]["S05"] is False

# B08: stage-name references must be resolved to the underlying image so a
# pinned slim base behind 'FROM <stage>' is not misclassified by S01/S13,
# and the referenced stage's USER configuration is inherited (S02).
def test_s01_s13_resolve_stage_references_and_platform_flag():
    df = (
        "FROM --platform=linux/amd64 node:22-slim@sha256:abc AS base\n"
        "FROM base\n"
        "USER app\n"
        'CMD ["node"]\n'
    )
    smells = evaluate_smells(df)["smells"]
    assert smells["S01"] is False, "digest-pinned base behind stage reference is pinned"
    assert smells["S13"] is False, "slim base behind stage reference is not heavyweight"

def test_s02_user_inherited_through_stage_reference():
    df = (
        "FROM alpine:3.20 AS base\n"
        "RUN adduser -D app\n"
        "USER app\n"
        "FROM base\n"
        'CMD ["sh"]\n'
    )
    assert evaluate_smells(df)["smells"]["S02"] is False

# B08/S01: registry hosts with ports must not be mistaken for tags.
def test_s01_registry_port_reference_parsing():
    assert evaluate_smells("FROM registry.example.com:5000/app\nCMD echo")["smells"]["S01"] is True
    assert evaluate_smells("FROM registry.example.com:5000/app:1.2.3\nCMD echo")["smells"]["S01"] is False

# B08/S13: digest-only references must still classify the image name.
def test_s13_digest_pinned_heavyweight_still_flagged():
    df = "FROM python@sha256:abcdef123456\nCMD echo"
    smells = evaluate_smells(df)["smells"]
    assert smells["S13"] is True, "digest-pinned full python image is still heavyweight"
    assert smells["S01"] is False, "digest pin satisfies S01"

# B12/S02: root with group suffix and numeric 0 with group must be detected.
def test_s02_root_with_group_variants_flagged():
    assert evaluate_smells("FROM alpine:3.18\nUSER root:root\nCMD echo")["smells"]["S02"] is True
    assert evaluate_smells("FROM alpine:3.18\nUSER 0:1000\nCMD echo")["smells"]["S02"] is True

# B12/S04: a shell-form ENTRYPOINT must be flagged even when the last startup
# instruction (CMD) is exec-form.
def test_s04_shell_entrypoint_with_exec_cmd_still_flagged():
    df = 'FROM alpine:3.18\nENTRYPOINT node server.js\nCMD ["--port", "8080"]'
    assert evaluate_smells(df)["smells"]["S04"] is True

# B10/S06: installing curl/wget via a package manager is not a download.
def test_s06_package_manager_install_of_curl_not_flagged():
    df = (
        "FROM debian:12-slim\n"
        "RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*\n"
        'CMD ["bash"]\n'
    )
    assert evaluate_smells(df)["smells"]["S06"] is False

# B10/S06: 'gpg --batch --verify' is a valid signature verification.
def test_s06_gpg_batch_verify_recognized():
    df = (
        "FROM alpine:3.20\n"
        "RUN wget https://example.com/y.tar.gz && gpg --batch --verify y.sig y.tar.gz\n"
        'CMD ["sh"]\n'
    )
    assert evaluate_smells(df)["smells"]["S06"] is False

def test_s06_unverified_https_download_flagged():
    df = (
        "FROM alpine:3.20\n"
        "RUN curl -fsSL https://example.com/install.sh -o install.sh && sh install.sh\n"
        'CMD ["sh"]\n'
    )
    assert evaluate_smells(df)["smells"]["S06"] is True

# B11/S08: compilers installed in the FINAL stage of a multi-stage build must
# be flagged; multi-stage does not grant a blanket exemption.
def test_s08_final_stage_compilers_in_multistage_flagged():
    df = (
        "FROM node:22 AS build\n"
        "RUN npm ci\n"
        "FROM node:22-slim\n"
        "RUN apt-get update && apt-get install -y build-essential && rm -rf /var/lib/apt/lists/*\n"
        'CMD ["node"]\n'
    )
    assert evaluate_smells(df)["smells"]["S08"] is True

# B11/S08: runtime libraries such as libgcc are not compilers.
def test_s08_runtime_library_libgcc_not_flagged():
    df = 'FROM alpine:3.20\nRUN apk add --no-cache libgcc\nCMD ["sh"]\n'
    assert evaluate_smells(df)["smells"]["S08"] is False

# B12/S10: option flags (--chown) must not hide a broad source copy.
def test_s10_chown_flag_does_not_hide_broad_copy():
    df = (
        "FROM node:22-slim\n"
        "COPY --chown=node:node . .\n"
        "RUN npm ci --omit=dev\n"
        'CMD ["node"]\n'
    )
    assert evaluate_smells(df)["smells"]["S10"] is True

# B12/S11: option flags before a remote source must not hide the remote ADD.
def test_s11_add_with_chown_flag_remote_flagged():
    df = "FROM alpine:3.18\nADD --chown=app:app https://example.com/archive.tar.gz /app"
    assert evaluate_smells(df)["smells"]["S11"] is True

# B12/S14: Docker applies the LAST HEALTHCHECK; a later NONE disables checks.
def test_s14_healthcheck_none_after_real_healthcheck_flagged():
    df = (
        "FROM alpine:3.18\n"
        "HEALTHCHECK --interval=30s CMD wget -qO- http://localhost/health || exit 1\n"
        "HEALTHCHECK NONE\n"
        "CMD echo"
    )
    assert evaluate_smells(df)["smells"]["S14"] is True

# B12/S15: only the last effective USER counts (Docker last-wins semantics).
def test_s15_last_effective_user_wins():
    assert evaluate_smells("FROM alpine:3.18\nUSER 1000\nUSER app\nCMD echo")["smells"]["S15"] is False
    assert evaluate_smells("FROM alpine:3.18\nUSER app\nUSER 1000\nCMD echo")["smells"]["S15"] is True

# B09: malformed argument-less instructions must not crash the detector suite
# (a crash would abort the entire evaluation phase).
def test_bare_instructions_do_not_crash():
    df = 'FROM alpine:3.20\nENV\nCOPY\nUSER\nCMD ["sh"]\n'
    res = evaluate_smells(df)
    assert "smells" in res
    assert len(res["smells"]) == 15


# ---------------------------------------------------------------------------
# Golden controls for the applicability mask (B19 / ADR 011, research plan
# section 24): positive, negative, and not-applicable controls as required
# by AGENTS.md section 3.

_APPLICABILITY_CONTROL_DF = (
    "FROM python:3.12-slim\n"
    "RUN pip install flask\n"
    "USER app\n"
    'CMD ["python", "app.py"]\n'
)

# Positive control: without a mask, every smell is applicable and S03 is
# evaluated normally (pip install without a requirements file -> present).
def test_applicability_positive_control_no_mask():
    res = evaluate_smells(_APPLICABILITY_CONTROL_DF)
    assert res["smells"]["S03"] is True
    assert res["metrics"]["applicable_smells"] == 15
    assert res["metrics"]["not_applicable_smells"] == []

# Not-applicable control: masked smells are None and excluded from both the
# numerator and the denominator (prevalence = present / applicable).
def test_applicability_mask_excludes_smells_from_metrics():
    res = evaluate_smells(_APPLICABILITY_CONTROL_DF, not_applicable_smells={"S03", "S09"})
    
    assert res["smells"]["S03"] is None
    assert res["smells"]["S09"] is None
    assert res["metrics"]["applicable_smells"] == 13
    assert res["metrics"]["not_applicable_smells"] == ["S03", "S09"]
    
    present = sum(1 for v in res["smells"].values() if v is True)
    assert res["metrics"]["present_smells"] == present
    assert res["metrics"]["prevalence"] == present / 13

# Negative control: the mask must not alter any unmasked smell verdict.
def test_applicability_mask_does_not_alter_unmasked_smells():
    res_full = evaluate_smells(_APPLICABILITY_CONTROL_DF)
    res_masked = evaluate_smells(_APPLICABILITY_CONTROL_DF, not_applicable_smells={"S03", "S09"})
    
    for s_id, value in res_masked["smells"].items():
        if s_id not in ("S03", "S09"):
            assert value == res_full["smells"][s_id], f"mask must not change {s_id}"

# Typos in the frozen mask must fail loudly, never silently shrink the catalog.
def test_applicability_mask_rejects_unknown_smell_ids():
    try:
        evaluate_smells(_APPLICABILITY_CONTROL_DF, not_applicable_smells={"S99"})
    except ValueError:
        pass
    else:
        raise AssertionError("unknown smell IDs in the mask must raise ValueError")
