set shell := ["bash", "-euo", "pipefail", "-c"]

# Display available experiment commands.
default:
    @just --list

# Build the submission PDF from latex/submission/ and open it.
pdf-submission:
    @echo "[PROGRESS] Building submission PDF..."
    @nix develop --command sh -c "cd latex/submission && latexmk -pdf -interaction=nonstopmode paper.tex"
    @echo "[SUCCESS] PDF built: latex/submission/paper.pdf"
    @open latex/submission/paper.pdf

# Validate the local environment.
doctor:
    @nix develop --command python3 experiment/src/dockerfile_smells/infrastructure/doctor.py

# Prepare and fetch the OpenTelemetry Demo benchmark source.
prepare-source:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/prepare_source.py"
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/copy_baselines.py"

# Validate the functional correctness of the upstream baseline Dockerfiles.
validate-baselines service="":
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/evaluation/validate_baselines.py {{service}}"

# Verify source and baseline integrity properties.
verify-source:
    @nix develop --command sh -c "cd experiment && uv run pytest tests/unit/test_source_integrity.py"

# Prepare and generate sanitized service build fixtures and conditions.
prepare-fixtures:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/fixtures/generate_fixtures.py"

# Verify build context and prompt condition isolation properties.
verify-fixtures:
    @nix develop --command sh -c "cd experiment && uv run pytest tests/unit/test_fixtures_and_prompts.py"

# Verify custom rule-based Dockerfile smell detectors.
test-smells:
    @nix develop --command sh -c "cd experiment && uv run pytest tests/unit/test_smells.py"

# Verify scanner wrappers and normalization properties.
verify-scanners:
    @nix develop --command sh -c "cd experiment && uv run pytest tests/unit/test_scanners.py"

# Generate the balanced, randomized 120-run experimental manifest.
create-manifest:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/create_manifest.py"

# Verify balance, distributions, and uniqueness of the manifest and audit sample.
verify-manifest:
    @nix develop --command sh -c "cd experiment && uv run pytest tests/unit/test_manifest.py"

# Freeze the experimental protocol manifest, checksums, and parameters before main study.
freeze:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/freeze.py"

# Verify that experimental parameters have not deviated from the frozen protocol.
verify-freeze:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/verify_freeze.py"

# Run the complete automated end-to-end local pilot validation workflow (offline & cost-free).
pilot:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/run_pilot.py"

# Run offline model-generation contract and extraction checks.
test-generation-mocked:
    @nix develop --command sh -c "cd experiment && uv run pytest tests/unit/test_generation.py"

# Run real, live model-generation API diagnostics over all four providers (requires .env.secrets).
test-api:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/verify_api_connections.py"

# Securely upload provider API keys to AWS Parameter Store (SecureString).
secrets-put:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/secrets_put.py"

# Securely destroy and delete provider API keys from AWS Parameter Store.
secrets-delete:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/secrets_delete.py"

# Scan workspace files, logs, and artifacts for potential credential leakage.
verify-no-secrets:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/leak_scanner.py"

# Gate and validate credentials state before powering up evaluation.
evaluation-up:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/gate_evaluation.py"
    @nix develop --command sh -c "cd experiment/infra && tofu apply -var=\"enable_generation=false\" -var=\"enable_evaluation=true\" -auto-approve"

# Tear down and terminate the Evaluation Worker EC2 instance.
evaluation-down:
    @nix develop --command sh -c "cd experiment/infra && tofu apply -var=\"enable_generation=false\" -var=\"enable_evaluation=false\" -auto-approve"

# Initialize OpenTofu environment.
tofu-init:
    @nix develop --command sh -c "cd experiment/infra && tofu init"

# Run OpenTofu infrastructure plan-based tests.
tofu-test:
    @nix develop --command sh -c "cd experiment/infra && tofu test"

# Generate and show the OpenTofu execution plan.
tofu-plan:
    @nix develop --command sh -c "cd experiment/infra && tofu plan"

# Provision the secure Generation Worker EC2 instance.
generation-up:
    @nix develop --command sh -c "cd experiment/infra && tofu init"
    @nix develop --command sh -c "cd experiment/infra && tofu apply -var=\"enable_evaluation=false\" -auto-approve"

# Terminate the Generation Worker EC2 instance.
generation-down:
    @nix develop --command sh -c "cd experiment/infra && tofu apply -var=\"enable_generation=false\" -var=\"enable_evaluation=false\" -auto-approve"

# Sync raw generation artifacts from S3.
generation-download:
    @nix develop --command sh -c "BUCKET=\$(tofu -chdir=experiment/infra output -raw s3_bucket) && aws s3 sync s3://\$BUCKET/raw/ experiment/results/raw/"

# Sync and persist all evaluation evidence and results from AWS S3 locally.
results-download:
    @echo "[PROGRESS] Synchronizing all evaluation results and evidence from AWS S3..."
    @nix develop --command sh -c "BUCKET=\$(tofu -chdir=experiment/infra output -raw s3_bucket) && mkdir -p experiment/results && aws s3 sync s3://\$BUCKET/results/ experiment/results/"
    @echo "[SUCCESS] Successfully synchronized and persisted all AWS S3 results to experiment/results/"

# Emergency/confirmatory command to wipe out all cloud resources and parameters.
destroy:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/secrets_delete.py" || true
    @nix develop --command sh -c "cd experiment/infra && tofu destroy -auto-approve"

# Run the automated end-to-end rehearsal on AWS cloud workers (add args="--real" for 1:1 production dry-run).
rehearsal-aws args="":
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/run_rehearsal_aws.py {{args}}"

# Run the automated end-to-end 120-run main study on AWS cloud workers.
study-aws:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/run_main_study_aws.py"

# Run main study Dockerfile generation (add args="--real" for live APIs).
generate args="":
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/generation/generate.py {{args}}"

# Run main study sequential SUT evaluation (build, liveness, scans, and oracles).
evaluate:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/evaluation/evaluate.py"

# Aggregate all 120 raw JSON/Grype outputs into a unified master Polars dataframe.
aggregate:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/analysis/aggregate.py"

# Execute statistical analysis and generate results-macros and LaTeX paper tables.
analyse:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/analysis/analyse.py"

# Execute visual plots compilation and compile professional paper figures.
plot:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/analysis/plot.py"

# Execute per-service visual plots compilation (generates detailed charts per benchmark service).
plot-services:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/analysis/plot_services.py"

# Aggregate and execute visual plots compilation on rehearsal-aws cloud data.
plot-rehearsal:
    @echo "[PROGRESS] Aggregating rehearsal-aws results..."
    @nix develop --command sh -c "cd experiment && USE_REHEARSAL_AWS=true uv run python3 src/dockerfile_smells/analysis/aggregate.py"
    @echo "[PROGRESS] Plotting rehearsal-aws results..."
    @nix develop --command sh -c "cd experiment && USE_REHEARSAL_AWS=true uv run python3 src/dockerfile_smells/analysis/plot.py"

# Run the complete end-to-end 120-run study rehearsal locally (offline & cost-free).
rehearsal:
    @echo "[PROGRESS] STARTING PRE-FREEZE FULL-STUDY MOCK REHEARSAL (120 RUNS)..."
    @just create-manifest
    @just generate
    @MOCK_EVALUATION=true just evaluate
    @just aggregate
    @just analyse
    @just plot
    @echo "[SUCCESS] END-TO-END MOCK REHEARSAL COMPLETED!"

# Run the live API, 4-run end-to-end local SUT compilation & oracle rehearsal (requires .env.secrets).
rehearsal-live:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/run_rehearsal.py"

# Run all quality checks, automated tests, and code coverage assertions.
test:
    @nix develop --command sh -c "cd experiment && uv run ruff check . && uv run mypy src && uv run pytest --cov=dockerfile_smells --cov-report=term-missing"
    @nix flake check

# Execute a scientifically sound, 100% double-blind compliant replication package in a separate anonymous repository folder.
anonymous-evaluation:
    @nix develop --command sh -c "cd experiment && uv run python3 src/dockerfile_smells/infrastructure/run_anonymous_evaluation.py"

# Run a double-blind, anonymized, end-to-end 8-run rehearsal on AWS cloud workers.
rehearsal-anonymous-aws:
    @nix develop --command sh -c "cd experiment && ANONYMOUS_REHEARSAL=true uv run python3 src/dockerfile_smells/infrastructure/run_anonymous_evaluation.py"
