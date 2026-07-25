import re
import sys
import hashlib
import time
import random
from pathlib import Path

# Add src folder to PYTHONPATH dynamically
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

_DOCKERFILE_INSTRUCTIONS = frozenset({
    "FROM", "RUN", "CMD", "LABEL", "MAINTAINER", "EXPOSE", "ENV", "ADD",
    "COPY", "ENTRYPOINT", "VOLUME", "USER", "WORKDIR", "ARG", "ONBUILD",
    "STOPSIGNAL", "HEALTHCHECK", "SHELL",
})
_HEREDOC_RE = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?")

def _is_plausible_dockerfile(lines):
    """
    Extraction rule 6 support: verifies that every line of an unfenced
    response is plausible Dockerfile content (an instruction, a comment, a
    blank line, a continuation of the previous line, or heredoc body).
    Free-form prose or stray markdown fences cause rejection. Content is
    only classified, never repaired (rules 7 and 8).
    """
    in_continuation = False
    heredoc_terminators = []

    for line in lines:
        stripped = line.strip()

        # Inside a heredoc body: consume until the terminator line
        if heredoc_terminators:
            if stripped == heredoc_terminators[-1]:
                heredoc_terminators.pop()
            continue

        # Continuation lines belong to the previous instruction
        if in_continuation:
            in_continuation = stripped.endswith("\\")
            continue

        if not stripped or stripped.startswith("#"):
            continue

        first_word = stripped.split()[0].upper()
        if first_word not in _DOCKERFILE_INSTRUCTIONS:
            return False

        # Track heredocs opened on this instruction line (RUN <<EOF ...)
        for m in _HEREDOC_RE.finditer(stripped):
            heredoc_terminators.append(m.group(1))

        in_continuation = stripped.endswith("\\")

    return True

def extract_dockerfile(raw_text):
    """
    Applies the study's 10 deterministic response extraction rules:
    1. Decode as UTF-8 (assumed by Python string)
    2. Normalize line endings to LF
    3. Remove leading and trailing blank lines
    4. When exactly one Markdown fence exists, extract its contents
    5. Otherwise accept complete response only if first non-empty line starts with FROM or # syntax=
    6. Reject responses with prose outside the Dockerfile
    7. Do not repair syntax
    8. Do not modify instructions
    9. Ensure one final newline
    10. Return (raw_text, extracted_text)
    """
    if not raw_text:
        return raw_text, None
        
    # 2. Normalize line endings to LF
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    
    # 3. Strip leading and trailing blank lines
    lines = normalized.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
        
    if not lines:
        return raw_text, None
        
    joined = "\n".join(lines)
    
    # 4. Extract when exactly one Markdown fence exists
    # Fences are matching ```dockerfile or ```sh or ```
    fence_pattern = re.compile(r"^```[a-zA-Z0-9_-]*$", re.MULTILINE)
    fences = list(fence_pattern.finditer(joined))
    
    if len(fences) == 2:
        start_idx = fences[0].end()
        end_idx = fences[1].start()
        extracted = joined[start_idx:end_idx].strip()
        # 6. Reject if there is non-empty prose outside the fences
        prose_before = joined[:fences[0].start()].strip()
        prose_after = joined[fences[1].end():].strip()
        if prose_before or prose_after:
            return raw_text, None
            
        # 9. Ensure exactly one trailing newline
        return raw_text, extracted + "\n"
        
    elif len(fences) > 2:
        # Multiple fences is a reject
        return raw_text, None
        
    elif len(fences) == 1:
        # A single unmatched fence implies markdown formatting around prose
        return raw_text, None
        
    # 5. No fences. Accept only if first non-empty line starts with FROM or # syntax=
    first_line = lines[0].strip()
    if first_line.startswith("FROM") or first_line.startswith("# syntax="):
        # 6. Reject when the response contains prose outside the Dockerfile
        if _is_plausible_dockerfile(lines):
            return raw_text, joined + "\n"
        return raw_text, None
        
    return raw_text, None

def retry_with_backoff(api_call_func, max_retries=5, initial_backoff=2.0, backoff_factor=2.0):
    """
    Executes an API call with exponential backoff and randomized jitter to mitigate transiency (e.g., 429s, 503s).
    """
    retries = 0
    backoff = initial_backoff
    while True:
        try:
            return api_call_func()
        except Exception as e:
            error_str = str(e).lower()
            is_transient = any(code in error_str for code in ["429", "rate_limit", "rate limit", "503", "500", "overloaded", "timeout", "connection"])
            if is_transient and retries < max_retries:
                jitter = random.uniform(0.5, 1.5)
                sleep_time = backoff * jitter
                print(f"    - [PROGRESS] Transient API error detected ({e}). Retrying in {sleep_time:.2f}s... (Attempt {retries+1}/{max_retries})", flush=True)
                time.sleep(sleep_time)
                retries += 1
                backoff *= backoff_factor
            else:
                raise e

class BaseAdapter:
    def __init__(self, model_id, api_key=None):
        self.model_id = model_id
        self.api_key = api_key
        
    def generate(self, prompt):
        # Protocol (ADR 009): no sampling parameters are sent to any provider;
        # every request uses the provider's default sampling configuration.
        # The effective configuration is recorded in the result's 'sampling'
        # field for provenance.
        raise NotImplementedError

    def calculate_cost(self, prompt_tokens, completion_tokens):
        # Known pricing entries (in USD per million tokens). Models without an
        # entry yield None (missing data) instead of a silently wrong fallback
        # price; the study lead must add authoritative rates per study model.
        pricing = {
            "gpt-4o": {"input": 5.0, "output": 15.0},
            "claude-3-5-sonnet": {"input": 3.0, "output": 15.0},
            "gemini-1.5-flash": {"input": 0.5, "output": 1.5},
            "kimi-k2.5": {"input": 1.0, "output": 2.0}
        }
        model_key = self.model_id.lower()
        matched_key = None
        for k in pricing.keys():
            if k in model_key:
                matched_key = k
                break
                
        if matched_key is None:
            # No authoritative rate known for this model - record missing cost
            return None
            
        rates = pricing[matched_key]
        cost = (prompt_tokens * rates["input"] / 1_000_000) + (completion_tokens * rates["output"] / 1_000_000)
        return round(cost, 6)

class OpenAIAdapter(BaseAdapter):
    def generate(self, prompt):
        import openai
        client = openai.OpenAI(api_key=self.api_key)
        
        # ADR 009: provider-default sampling; no temperature parameter is sent
        kwargs = {
            "model": self.model_id,
            "messages": [{"role": "user", "content": prompt}]
        }
        sampling = "provider-default"
            
        def api_call():
            return client.chat.completions.create(**kwargs)
        res = retry_with_backoff(api_call)
        
        raw_response = res.choices[0].message.content
        raw, extracted = extract_dockerfile(raw_response)
        
        prompt_tokens = res.usage.prompt_tokens
        completion_tokens = res.usage.completion_tokens
        cost = self.calculate_cost(prompt_tokens, completion_tokens)
        
        return {
            "raw_response": raw,
            "extracted_dockerfile": extracted,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": res.usage.total_tokens,
                "estimated": False
            },
            "cost_usd": cost,
            "sampling": sampling,
            "provider": "openai",
            "model_id": self.model_id
        }

class AnthropicAdapter(BaseAdapter):
    def generate(self, prompt):
        import anthropic
        client = anthropic.Anthropic(api_key=self.api_key)
        
        # ADR 009: provider-default sampling; no temperature parameter is sent
        kwargs = {
            "model": self.model_id,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4000
        }
        sampling = "provider-default"
            
        def api_call():
            return client.messages.create(**kwargs)
        res = retry_with_backoff(api_call)
        
        # Safely extract text from potentially multi-block content (supporting Claude 3.7 ThinkingBlocks)
        raw_response = ""
        for block in res.content:
            if hasattr(block, "text"):
                raw_response += block.text
                
        raw, extracted = extract_dockerfile(raw_response)
        
        prompt_tokens = res.usage.input_tokens
        completion_tokens = res.usage.output_tokens
        cost = self.calculate_cost(prompt_tokens, completion_tokens)
        
        return {
            "raw_response": raw,
            "extracted_dockerfile": extracted,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
                "estimated": False
            },
            "cost_usd": cost,
            "sampling": sampling,
            "provider": "anthropic",
            "model_id": self.model_id
        }

class GoogleAdapter(BaseAdapter):
    def generate(self, prompt):
        from google import genai
        
        client = genai.Client(api_key=self.api_key)
        
        # ADR 009: provider-default sampling; no generation config is sent
        kwargs = {
            "model": self.model_id,
            "contents": prompt
        }
        sampling = "provider-default"
            
        def api_call():
            return client.models.generate_content(**kwargs)
        res = retry_with_backoff(api_call)
        
        raw_response = res.text
        raw, extracted = extract_dockerfile(raw_response)
        
        # Retrieve usage metadata safely under the new google-genai SDK response contract.
        # Estimated fallbacks are explicitly marked so they are distinguishable
        # from measured token counts in the derived data.
        tokens_estimated = False
        try:
            prompt_tokens = res.usage_metadata.prompt_token_count
            completion_tokens = res.usage_metadata.candidates_token_count
            total_tokens = res.usage_metadata.total_token_count
        except Exception:
            prompt_tokens = len(prompt) // 4
            completion_tokens = len(raw_response) // 4
            total_tokens = prompt_tokens + completion_tokens
            tokens_estimated = True
            
        cost = self.calculate_cost(prompt_tokens, completion_tokens)
        
        return {
            "raw_response": raw,
            "extracted_dockerfile": extracted,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "estimated": tokens_estimated
            },
            "cost_usd": cost,
            "sampling": sampling,
            "provider": "google",
            "model_id": self.model_id
        }

class MoonshotAdapter(BaseAdapter):
    def generate(self, prompt):
        import openai
        # Point OpenAI client to Moonshot custom base URL (.ai global endpoint)
        client = openai.OpenAI(
            api_key=self.api_key,
            base_url="https://api.moonshot.ai/v1"
        )
        
        # ADR 009: provider-default sampling; no temperature parameter is sent
        kwargs = {
            "model": self.model_id,
            "messages": [{"role": "user", "content": prompt}]
        }
        sampling = "provider-default"
            
        def api_call():
            return client.chat.completions.create(**kwargs)
        res = retry_with_backoff(api_call)
        
        raw_response = res.choices[0].message.content
        raw, extracted = extract_dockerfile(raw_response)
        
        prompt_tokens = res.usage.prompt_tokens
        completion_tokens = res.usage.completion_tokens
        cost = self.calculate_cost(prompt_tokens, completion_tokens)
        
        return {
            "raw_response": raw,
            "extracted_dockerfile": extracted,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": res.usage.total_tokens,
                "estimated": False
            },
            "cost_usd": cost,
            "sampling": sampling,
            "provider": "moonshot",
            "model_id": self.model_id
        }

class MockAdapter(BaseAdapter):
    """
    Mock adapter supporting offline contract testing without API keys.
    """
    def generate(self, prompt):
        # Calculate prompt checksum to make output deterministic
        checksum = hashlib.sha256(prompt.encode()).hexdigest()
        
        raw_response = (
            f"```dockerfile\n"
            f"# Auto-generated SUT configuration\n"
            f"# Prompt SHA: {checksum}\n"
            f"FROM alpine:3.20\n"
            f"RUN apk add --no-cache curl\n"
            f"CMD [\"sh\", \"-c\", \"sleep 300\"]\n"
            f"```"
        )
        
        raw, extracted = extract_dockerfile(raw_response)
        
        return {
            "raw_response": raw,
            "extracted_dockerfile": extracted,
            "usage": {
                "prompt_tokens": len(prompt) // 4,
                "completion_tokens": 150,
                "total_tokens": (len(prompt) // 4) + 150,
                "estimated": True
            },
            "cost_usd": 0.0,
            "sampling": "mock",
            "provider": "mock",
            "model_id": self.model_id
        }

# Single source of truth mapping anonymized model codes to provider, adapter
# class, and the protocol-selected model identifier. Used by the main-study
# generation driver and the pilot runner so they cannot diverge.
PROVIDER_MAPPING = {
    "m1": ("openai", OpenAIAdapter, "gpt-5.5"),
    "m2": ("anthropic", AnthropicAdapter, "claude-sonnet-5"),
    "m3": ("google", GoogleAdapter, "gemini-3.6-flash"),
    "m4": ("moonshot", MoonshotAdapter, "kimi-k3"),
}
