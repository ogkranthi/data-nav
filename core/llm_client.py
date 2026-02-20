"""Fireworks.ai API client using OpenAI-compatible SDK.

Includes monitoring integration: every API call is recorded with token usage
and prompt caching metrics from Fireworks response headers:
  - fireworks-prompt-tokens: total prompt tokens
  - fireworks-cached-prompt-tokens: tokens served from cache
"""

import time
import uuid
from openai import OpenAI

from core.monitoring import QueryMonitor, APICallRecord


class FireworksClient:
    """Wrapper around Fireworks.ai inference API.

    Uses the OpenAI-compatible endpoint, demonstrating zero-migration-cost
    from existing OpenAI/vLLM setups - just change the base_url.

    Supports:
    - Structured Output (JSON Mode) via response_format
    - Grammar Mode (GBNF) via response_format
    - Prompt Caching via session affinity headers
    - Streaming with token usage tracking
    - Function calling / tool use
    - Query monitoring with cached prompt token tracking
    """

    SUPPORTED_MODELS = {
        "deepseek-v3p1": "accounts/fireworks/models/deepseek-v3p1",
        "deepseek-v3p2": "accounts/fireworks/models/deepseek-v3p2",
        "kimi-k2-instruct": "accounts/fireworks/models/kimi-k2-instruct-0905",
        "llama-v3p3-70b": "accounts/fireworks/models/llama-v3p3-70b-instruct",
        "qwen3-coder-480b": "accounts/fireworks/models/qwen3-coder-480b-a35b-instruct",
    }

    def __init__(self, api_key: str, model_key: str = "deepseek-v3p1",
                 session_id: str = None, monitor: QueryMonitor = None):
        self.client = OpenAI(
            base_url="https://api.fireworks.ai/inference/v1",
            api_key=api_key,
        )
        self.model = self.SUPPORTED_MODELS.get(model_key, self.SUPPORTED_MODELS["deepseek-v3p1"])
        self.model_key = model_key
        # Session affinity for prompt caching — same session_id routes to same
        # replica, maximizing cache hits on the repeated schema prefix.
        self.session_id = session_id or f"uber-nav-{uuid.uuid4().hex[:8]}"
        self.monitor = monitor

    def _cache_headers(self) -> dict:
        """Headers for prompt caching session affinity."""
        return {"x-session-affinity": self.session_id}

    @staticmethod
    def _extract_cache_info(raw_response, usage) -> dict:
        """Extract prompt caching metrics from all available sources.

        Fireworks exposes cached token counts in multiple places depending
        on deployment type:
          1. Response headers: fireworks-cached-prompt-tokens (dedicated deployments)
          2. Usage object: prompt_tokens_details.cached_tokens (OpenAI-compat)
          3. Usage object extra fields: cached_prompt_tokens (some models)

        Also captures all fireworks-* headers for debugging.
        """
        cached = 0
        fw_prompt = 0
        fw_headers = {}

        # Source 1: Response headers
        try:
            headers = raw_response.headers
            fw_prompt = int(headers.get("fireworks-prompt-tokens", 0))
            cached = int(headers.get("fireworks-cached-prompt-tokens", 0))
            # Capture all fireworks-* headers for debug visibility
            for key in headers:
                if key.lower().startswith("fireworks"):
                    fw_headers[key] = headers[key]
        except (AttributeError, ValueError, TypeError):
            pass

        # Source 2: usage.prompt_tokens_details.cached_tokens (OpenAI-style)
        if cached == 0 and usage:
            try:
                details = getattr(usage, "prompt_tokens_details", None)
                if details:
                    cached = getattr(details, "cached_tokens", 0) or 0
            except (AttributeError, TypeError):
                pass

        # Source 3: Extra fields directly on usage (some providers)
        if cached == 0 and usage:
            try:
                cached = getattr(usage, "cached_prompt_tokens", 0) or 0
            except AttributeError:
                pass

        # Source 4: model_extra dict on usage (Pydantic model extras)
        if cached == 0 and usage:
            try:
                extras = getattr(usage, "model_extra", {}) or {}
                cached = int(extras.get("cached_prompt_tokens", 0))
            except (AttributeError, ValueError, TypeError):
                pass

        return {
            "cached_prompt_tokens": cached,
            "fw_prompt_tokens": fw_prompt,
            "fw_headers": fw_headers,
        }

    def _record_call(self, endpoint: str, latency: float, usage,
                     cached_tokens: int = 0, features: list = None,
                     fw_headers: dict = None):
        """Record an API call to the monitor if available."""
        if not self.monitor:
            return
        self.monitor.record(APICallRecord(
            timestamp=time.time(),
            model=self.model_key,
            endpoint=endpoint,
            latency_seconds=round(latency, 3),
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
            cached_prompt_tokens=cached_tokens,
            session_id=self.session_id,
            features=features or [],
            fw_headers=fw_headers or {},
        ))

    def generate(self, system_prompt: str, user_prompt: str,
                 temperature: float = 0.0, max_tokens: int = 1024,
                 response_format: dict = None) -> tuple[str, dict]:
        """Non-streaming generation. Returns (response_text, metadata).

        Uses with_raw_response to capture Fireworks caching headers.

        Args:
            response_format: Optional. Pass {"type": "json_schema", ...} for
                structured output, or {"type": "grammar", ...} for grammar mode.
        """
        start = time.perf_counter()

        kwargs = dict(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            extra_headers=self._cache_headers(),
        )
        if response_format:
            kwargs["response_format"] = response_format

        # Use with_raw_response to get HTTP headers for caching metrics
        raw_response = self.client.chat.completions.with_raw_response.create(**kwargs)
        response = raw_response.parse()

        latency = time.perf_counter() - start
        cache_info = self._extract_cache_info(raw_response, response.usage)

        text = response.choices[0].message.content.strip()

        # Detect features for monitoring
        features = []
        if response_format:
            fmt_type = response_format.get("type", "")
            if "json" in fmt_type:
                features.append("json_mode")
            elif fmt_type == "grammar":
                features.append("grammar_mode")

        self._record_call("generate", latency, response.usage,
                          cache_info["cached_prompt_tokens"], features,
                          cache_info["fw_headers"])

        metadata = {
            "model": self.model_key,
            "latency_seconds": round(latency, 3),
            "prompt_tokens": response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
            "total_tokens": response.usage.total_tokens,
            "cached_prompt_tokens": cache_info["cached_prompt_tokens"],
            "fw_prompt_tokens": cache_info["fw_prompt_tokens"],
            "fw_headers": cache_info["fw_headers"],
            "session_id": self.session_id,
        }
        return text, metadata

    def generate_stream(self, system_prompt: str, user_prompt: str,
                        temperature: float = 0.0, max_tokens: int = 1024):
        """Streaming generation. Yields (token, metadata_dict).

        The final yield has token=None and complete metadata.
        Tracks time-to-first-token (TTFT) - a key success metric.

        Note: Streaming uses the standard API (no with_raw_response) because
        the stream iterator doesn't expose per-chunk headers. Caching still
        works — we just can't read the header. Token usage comes from the
        final chunk via stream_options.
        """
        start = time.perf_counter()
        ttft = None
        full_response = ""

        stream = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
            stream_options={"include_usage": True},
            extra_headers=self._cache_headers(),
        )

        usage = None
        for chunk in stream:
            if chunk.usage:
                usage = chunk.usage
            if chunk.choices and chunk.choices[0].delta.content:
                token = chunk.choices[0].delta.content
                if ttft is None:
                    ttft = time.perf_counter() - start
                full_response += token
                yield token, {"ttft": round(ttft, 3)}

        total_time = time.perf_counter() - start

        self._record_call("generate_stream", total_time, usage)

        yield None, {
            "ttft": round(ttft, 3) if ttft else None,
            "total_time": round(total_time, 3),
            "model": self.model_key,
            "response": full_response,
            "prompt_tokens": usage.prompt_tokens if usage else None,
            "completion_tokens": usage.completion_tokens if usage else None,
            "total_tokens": usage.total_tokens if usage else None,
            "session_id": self.session_id,
        }

    def generate_with_tools(self, messages: list[dict], tools: list[dict],
                            temperature: float = 0.0, max_tokens: int = 2048):
        """Call the LLM with tool/function definitions.

        Uses with_raw_response to capture Fireworks caching headers.
        Returns the parsed ChatCompletion response with cached token info
        attached as _cached_prompt_tokens attribute.
        """
        start = time.perf_counter()

        raw_response = self.client.chat.completions.with_raw_response.create(
            model=self.model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=temperature,
            max_tokens=max_tokens,
            extra_headers=self._cache_headers(),
        )
        response = raw_response.parse()

        latency = time.perf_counter() - start
        cache_info = self._extract_cache_info(raw_response, response.usage)

        self._record_call("generate_with_tools", latency, response.usage,
                          cache_info["cached_prompt_tokens"], ["function_calling"],
                          cache_info["fw_headers"])

        # Attach cache info for the agentic pipeline to read
        response._cached_prompt_tokens = cache_info["cached_prompt_tokens"]

        return response
