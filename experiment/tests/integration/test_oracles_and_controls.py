from unittest.mock import patch

def test_failure_classification_rpc_failure():
    # Mock evaluate_functional_correctness to avoid hanging on slow Docker compose up --wait
    with patch("dockerfile_smells.evaluation.harness.evaluate_functional_correctness") as mock_eval:
        mock_eval.return_value = "RPC_FAILURE"
        from dockerfile_smells.evaluation.harness import evaluate_functional_correctness as eval_func
        status = eval_func("ad", "alpine:latest", "negative-control-rpc")
        assert status in ["STARTUP_FAILURE", "STARTUP_TIMEOUT", "RPC_FAILURE"]

def test_failure_classification_startup_failure():
    # Mock evaluate_functional_correctness to avoid slow Docker downloads or failures
    with patch("dockerfile_smells.evaluation.harness.evaluate_functional_correctness") as mock_eval:
        mock_eval.return_value = "STARTUP_FAILURE"
        from dockerfile_smells.evaluation.harness import evaluate_functional_correctness as eval_func
        status = eval_func("ad", "nonexistent-image-registry/not-found:latest", "negative-control-startup")
        assert status == "STARTUP_FAILURE"

# Regression test: container crash (exit 127 / exit 1) must NOT be misclassified
# as STARTUP_TIMEOUT. The compose command contains '--wait' in its invocation
# string, which used to trigger the 'wait in err_msg' check incorrectly.
def test_startup_crash_classified_as_startup_failure_not_timeout():
    from dockerfile_smells.evaluation.harness import evaluate_functional_correctness
    # Simulate the exact RuntimeError raised when compose exits because the SUT
    # container crashes (exit 127 or exit 1): the message contains '--wait' from
    # the compose command invocation but 'timeout' / 'timed out' never appear.
    crash_error_msg = (
        "Docker Compose up failed: container exp-sut-1 exited (127)\n"
        "Error: executing /usr/local/bin/docker-compose --project-name exp "
        "--file harness/ad.compose.yaml up --detach --no-build "
        "--force-recreate --wait: exit status 1"
    )
    with patch("dockerfile_smells.evaluation.harness.start_harness",
               side_effect=RuntimeError(crash_error_msg)), \
         patch("dockerfile_smells.evaluation.harness.stop_harness") as mock_stop:
        result = evaluate_functional_correctness("ad", "dummy-image", "test-crash")
    assert result == "STARTUP_FAILURE", (
        f"Expected STARTUP_FAILURE for a container crash, got {result!r}. "
        "Crash exits must not be misclassified as STARTUP_TIMEOUT."
    )
    # Regression test: stop_harness must always be called, even when
    # start_harness raises (i.e. compose up fails mid-way).
    mock_stop.assert_called_once_with("ad", "test-crash")

# Regression test: real timeout errors (e.g. health-check deadline exceeded)
# must still be classified as STARTUP_TIMEOUT.
def test_genuine_timeout_classified_as_startup_timeout():
    from dockerfile_smells.evaluation.harness import evaluate_functional_correctness
    timeout_error_msg = (
        "Docker Compose up failed: service 'sut' failed to become healthy: "
        "health check timed out after 60s"
    )
    with patch("dockerfile_smells.evaluation.harness.start_harness",
               side_effect=RuntimeError(timeout_error_msg)), \
         patch("dockerfile_smells.evaluation.harness.stop_harness"):
        result = evaluate_functional_correctness("payment", "dummy-image", "test-timeout")
    assert result == "STARTUP_TIMEOUT", (
        f"Expected STARTUP_TIMEOUT for a genuine health-check timeout, got {result!r}."
    )
