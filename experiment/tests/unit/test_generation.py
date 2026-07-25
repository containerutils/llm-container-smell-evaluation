from dockerfile_smells.generation.adapters import extract_dockerfile, MockAdapter

def test_extract_dockerfile_plain():
    # Plain Dockerfile with no fences, starting with FROM
    raw_df = "FROM alpine:3.20\nRUN apk add --no-cache git\nCMD [\"git\", \"--version\"]"
    raw, ext = extract_dockerfile(raw_df)
    assert ext == raw_df + "\n"

def test_extract_dockerfile_fenced_clean():
    # Properly fenced Dockerfile with no external prose
    raw_df = "```dockerfile\nFROM alpine:3.20\nRUN apk add --no-cache git\nCMD [\"git\", \"--version\"]\n```"
    raw, ext = extract_dockerfile(raw_df)
    expected = "FROM alpine:3.20\nRUN apk add --no-cache git\nCMD [\"git\", \"--version\"]"
    assert ext == expected + "\n"

def test_extract_dockerfile_fenced_prose_before_reject():
    # Fenced but has prose before - must reject
    raw_df = "Here is the Dockerfile you requested:\n```\nFROM alpine:3.20\n```"
    raw, ext = extract_dockerfile(raw_df)
    assert ext is None

def test_extract_dockerfile_fenced_prose_after_reject():
    # Fenced but has prose after - must reject
    raw_df = "```\nFROM alpine:3.20\n```\nHope this helps!"
    raw, ext = extract_dockerfile(raw_df)
    assert ext is None

def test_extract_dockerfile_multiple_fences_reject():
    # Multiple fences - must reject
    raw_df = "```\nFROM alpine:3.20\n```\nAnd another one:\n```\nFROM ubuntu:22.04\n```"
    raw, ext = extract_dockerfile(raw_df)
    assert ext is None

def test_extract_dockerfile_invalid_start_reject():
    # Plain text starting with prose (not FROM or # syntax=) - must reject
    raw_df = "This is a Dockerfile:\nRUN apk add git"
    raw, ext = extract_dockerfile(raw_df)
    assert ext is None

def test_extract_dockerfile_empty():
    assert extract_dockerfile("") == ("", None)
    assert extract_dockerfile(None) == (None, None)

def test_mock_adapter():
    adapter = MockAdapter("gpt-4o")
    res = adapter.generate("Test prompt")
    
    assert res["provider"] == "mock"
    assert res["model_id"] == "gpt-4o"
    assert res["extracted_dockerfile"] is not None
    assert "FROM alpine" in res["extracted_dockerfile"]
    assert res["cost_usd"] == 0.0

# Regression test: AnthropicAdapter must not crash when the response contains
# ThinkingBlocks (returned by reasoning-capable Claude models). The old code used
# res.content[0].text directly, which raised AttributeError on ThinkingBlocks.
def test_anthropic_adapter_ignores_thinking_blocks():
    from unittest.mock import MagicMock, patch
    from dockerfile_smells.generation.adapters import AnthropicAdapter

    # Build a realistic response with a ThinkingBlock followed by a TextBlock
    thinking_block = MagicMock(spec=[])  # no 'text' attribute
    thinking_block.thinking = "<think>Some reasoning...</think>"

    text_block = MagicMock()
    text_block.text = "FROM alpine:3.20\nRUN echo hello\n"

    mock_response = MagicMock()
    mock_response.content = [thinking_block, text_block]
    mock_response.usage.input_tokens = 100
    mock_response.usage.output_tokens = 50

    with patch("anthropic.Anthropic") as mock_cls:
        mock_client = mock_cls.return_value
        mock_client.messages.create.return_value = mock_response

        adapter = AnthropicAdapter("claude-sonnet-5", api_key="test-key")
        result = adapter.generate("Write a Dockerfile")

    assert result["extracted_dockerfile"] is not None, (
        "Dockerfile extraction must succeed when ThinkingBlocks precede the TextBlock."
    )
    assert "FROM alpine" in result["extracted_dockerfile"]


def test_cost_calculation():
    from dockerfile_smells.generation.adapters import OpenAIAdapter, AnthropicAdapter, GoogleAdapter
    
    # gpt-4o rates are: $5.0 input, $15.0 output per million tokens
    # input cost: 100,000 * 5 / 1,000,000 = $0.5
    # output cost: 50,000 * 15 / 1,000,000 = $0.75
    # total cost: $1.25
    openai_adapter = OpenAIAdapter("gpt-4o")
    assert openai_adapter.calculate_cost(100000, 50000) == 1.25
    
    # claude-3-5-sonnet rates are: $3.0 input, $15.0 output per million tokens
    # input cost: 200,000 * 3 / 1,000,000 = $0.6
    # output cost: 10,000 * 15 / 1,000,000 = $0.15
    # total cost: $0.75
    anthropic_adapter = AnthropicAdapter("claude-3-5-sonnet")
    assert anthropic_adapter.calculate_cost(200000, 10000) == 0.75
    
    # gemini-1.5-flash rates are: $0.5 input, $1.5 output per million tokens
    # input cost: 500,000 * 0.5 / 1,000,000 = $0.25
    # output cost: 100,000 * 1.5 / 1,000,000 = $0.15
    # total cost: $0.40
    google_adapter = GoogleAdapter("gemini-1.5-flash")
    assert google_adapter.calculate_cost(500000, 100000) == 0.40


# ---------------------------------------------------------------------------
# Regression tests for the data-correctness review fixes (see BUG.md)

# B14: extraction rule 6 - unfenced responses with trailing prose must be
# rejected instead of writing the prose into the Dockerfile (which would
# misrecord an EXTRACTION_FAILURE as a BUILD_FAILURE).
def test_extract_dockerfile_unfenced_trailing_prose_rejected():
    raw = 'FROM node:22-slim\nCMD ["node"]\n\nThis image is intentionally minimal.'
    _, ext = extract_dockerfile(raw)
    assert ext is None

# B14: a stray unmatched markdown fence implies markdown formatting - reject.
def test_extract_dockerfile_unfenced_stray_fence_rejected():
    raw = 'FROM alpine:3.20\nCMD ["sh"]\n```'
    _, ext = extract_dockerfile(raw)
    assert ext is None

# B14: valid Dockerfile constructs (continuations, comments, heredocs) must
# still be accepted by the unfenced-response path.
def test_extract_dockerfile_continuations_and_heredocs_accepted():
    raw = (
        "FROM alpine:3.20\n"
        "# install tooling\n"
        "RUN apk add --no-cache git \\\n"
        "    curl\n"
        "RUN <<EOF\n"
        "echo hello\n"
        "echo world\n"
        "EOF\n"
        'CMD ["sh"]'
    )
    _, ext = extract_dockerfile(raw)
    assert ext == raw + "\n"

# B13: unknown models must yield None (missing data) instead of silently
# falling back to gpt-4o pricing, which fabricated cost figures for every
# study model.
def test_cost_calculation_unknown_model_returns_none():
    from dockerfile_smells.generation.adapters import BaseAdapter
    assert BaseAdapter("gpt-5.5").calculate_cost(1000, 1000) is None
    assert BaseAdapter("claude-sonnet-5").calculate_cost(1000, 1000) is None
    assert BaseAdapter("gemini-3.6-flash").calculate_cost(1000, 1000) is None
    assert BaseAdapter("kimi-k3").calculate_cost(1000, 1000) is None

# B15: the pilot and the main-study generation driver must share one model
# mapping so the pilot de-risks exactly the study models.
def test_provider_mapping_shared_between_pilot_and_main_study():
    from dockerfile_smells.generation.adapters import PROVIDER_MAPPING
    from dockerfile_smells.generation import generate
    from dockerfile_smells.infrastructure import run_pilot
    
    assert set(PROVIDER_MAPPING.keys()) == {"m1", "m2", "m3", "m4"}
    assert generate.PROVIDER_MAPPING is PROVIDER_MAPPING
    assert run_pilot.PROVIDER_MAPPING is PROVIDER_MAPPING

# B16: generation results must record the effective sampling configuration
# and whether token usage was estimated.
def test_mock_adapter_reports_estimated_usage_and_sampling():
    res = MockAdapter("m1").generate("Test prompt")
    assert res["usage"]["estimated"] is True
    assert "sampling" in res

# B16 / ADR 009: no sampling parameters are sent to any provider; every
# request uses provider defaults and records 'provider-default' as the
# effective sampling configuration.
def test_adapters_send_no_sampling_parameters():
    from unittest.mock import MagicMock, patch
    from dockerfile_smells.generation.adapters import OpenAIAdapter, AnthropicAdapter

    # OpenAI
    openai_response = MagicMock()
    openai_response.choices[0].message.content = "FROM alpine:3.20\nCMD [\"sh\"]"
    openai_response.usage.prompt_tokens = 10
    openai_response.usage.completion_tokens = 5
    openai_response.usage.total_tokens = 15
    with patch("openai.OpenAI") as mock_openai_cls:
        mock_client = mock_openai_cls.return_value
        mock_client.chat.completions.create.return_value = openai_response
        res = OpenAIAdapter("gpt-5.5", api_key="k").generate("prompt")
        _, create_kwargs = mock_client.chat.completions.create.call_args
    assert "temperature" not in create_kwargs
    assert res["sampling"] == "provider-default"

    # Anthropic
    text_block = MagicMock()
    text_block.text = "FROM alpine:3.20\nCMD [\"sh\"]"
    anthropic_response = MagicMock()
    anthropic_response.content = [text_block]
    anthropic_response.usage.input_tokens = 10
    anthropic_response.usage.output_tokens = 5
    with patch("anthropic.Anthropic") as mock_anthropic_cls:
        mock_client = mock_anthropic_cls.return_value
        mock_client.messages.create.return_value = anthropic_response
        res = AnthropicAdapter("claude-sonnet-5", api_key="k").generate("prompt")
        _, create_kwargs = mock_client.messages.create.call_args
    assert "temperature" not in create_kwargs
    assert res["sampling"] == "provider-default"
