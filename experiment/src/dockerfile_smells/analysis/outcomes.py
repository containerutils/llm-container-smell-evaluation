"""
Shared functional-outcome vocabulary for the analysis pipeline.

The evaluation phase records one of:
- FUNCTIONAL_SUCCESS: image built, oracle passed, SUT stayed alive
- RPC_FAILURE:        image built and started, oracle or liveness failed
- STARTUP_TIMEOUT:    image built, compose startup timed out
- STARTUP_FAILURE:    image built, compose startup failed
- BUILD_FAILURE:      docker build failed
- EXTRACTION_FAILURE: no Dockerfile could be extracted from the response
- MISSING:            no outcome recorded for the scheduled run

Build success means the Docker image build itself succeeded, regardless of
later runtime or oracle results. EXTRACTION_FAILURE and MISSING rows never
attempted a build and must not be counted as build successes.
"""

BUILD_SUCCESS_OUTCOMES = frozenset({
    "FUNCTIONAL_SUCCESS",
    "RPC_FAILURE",
    "STARTUP_TIMEOUT",
    "STARTUP_FAILURE",
})

def is_build_success(outcome):
    """Returns True when the given functional outcome implies a successful image build."""
    return outcome in BUILD_SUCCESS_OUTCOMES
