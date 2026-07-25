import pytest
from unittest.mock import patch

from dockerfile_smells.evaluation.harness import evaluate_functional_correctness

# Regression (B06): the old classifier matched exception message substrings.
# str(AssertionError(...)) never contains "assertionerror" and no oracle
# message contains "oracle", so every oracle failure was misclassified as
# STARTUP_FAILURE and RPC_FAILURE was unreachable. Classification is now by
# pipeline phase.

def _patched(target, **kwargs):
    return patch(f"dockerfile_smells.evaluation.harness.{target}", **kwargs)

def test_oracle_assertion_classified_as_rpc_failure():
    with _patched("start_harness", return_value=True), \
         _patched("stop_harness") as mock_stop, \
         _patched("verify_ad_service", side_effect=AssertionError("AdService returned zero advertisements!")):
        result = evaluate_functional_correctness("ad", "img", "proj")
    assert result == "RPC_FAILURE", (
        f"Oracle assertion must be RPC_FAILURE, got {result!r}."
    )
    mock_stop.assert_called_once_with("ad", "proj")

def test_grpcurl_timeout_after_startup_classified_as_rpc_failure():
    # A grpcurl timeout happens AFTER successful startup; it must not be
    # misclassified as STARTUP_TIMEOUT.
    err = RuntimeError("Failed to execute grpcurl to oteldemo.PaymentService/Charge: timed out")
    with _patched("start_harness", return_value=True), \
         _patched("stop_harness"), \
         _patched("verify_payment_service", side_effect=err):
        result = evaluate_functional_correctness("payment", "img", "proj")
    assert result == "RPC_FAILURE"

def test_post_rpc_crash_classified_as_rpc_failure():
    with _patched("start_harness", return_value=True), \
         _patched("stop_harness"), \
         _patched("verify_ad_service", return_value=True), \
         _patched("check_sut_running", return_value=False), \
         _patched("time.sleep", new=lambda s: None):
        result = evaluate_functional_correctness("ad", "img", "proj")
    assert result == "RPC_FAILURE", (
        "A SUT crash after the business RPC is a runtime failure, not a startup failure."
    )

def test_startup_crash_classified_as_startup_failure():
    err = RuntimeError(
        "Docker Compose up failed: container exp-sut-1 exited (127) "
        "--force-recreate --wait: exit status 1"
    )
    with _patched("start_harness", side_effect=err), _patched("stop_harness"):
        result = evaluate_functional_correctness("ad", "img", "proj")
    assert result == "STARTUP_FAILURE"

def test_startup_timeout_classified_as_startup_timeout():
    err = RuntimeError("Docker Compose up failed: health check timed out after 60s")
    with _patched("start_harness", side_effect=err), _patched("stop_harness"):
        result = evaluate_functional_correctness("payment", "img", "proj")
    assert result == "STARTUP_TIMEOUT"

def test_functional_success_path():
    with _patched("start_harness", return_value=True), \
         _patched("stop_harness") as mock_stop, \
         _patched("verify_recommendation_service", return_value=True), \
         _patched("check_sut_running", return_value=True), \
         _patched("time.sleep", new=lambda s: None):
        result = evaluate_functional_correctness("recommendation", "img", "proj")
    assert result == "FUNCTIONAL_SUCCESS"
    mock_stop.assert_called_once_with("recommendation", "proj")

def test_unknown_service_is_a_programming_error():
    with pytest.raises(ValueError):
        evaluate_functional_correctness("unknown-service", "img", "proj")
