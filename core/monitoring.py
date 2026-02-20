"""Query monitoring and prompt caching metrics for Fireworks API calls.

Tracks every API call with latency, token usage, and cached prompt token
counts extracted from Fireworks response headers:
  - fireworks-prompt-tokens: total prompt tokens
  - fireworks-cached-prompt-tokens: tokens served from cache (faster + cheaper)
"""

import time
from dataclasses import dataclass, field


@dataclass
class APICallRecord:
    """Single API call record."""
    timestamp: float
    model: str
    endpoint: str  # "generate", "generate_stream", "generate_with_tools"
    latency_seconds: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_prompt_tokens: int = 0
    session_id: str = ""
    features: list = field(default_factory=list)  # e.g. ["json_mode", "grammar_mode"]
    fw_headers: dict = field(default_factory=dict)  # raw fireworks-* response headers


class QueryMonitor:
    """In-memory store for API call monitoring.

    Designed to be stored in Streamlit session state so metrics persist
    across reruns within a single user session.
    """

    def __init__(self):
        self.calls: list[APICallRecord] = []

    def record(self, call: APICallRecord):
        self.calls.append(call)

    @property
    def total_calls(self) -> int:
        return len(self.calls)

    @property
    def total_tokens_used(self) -> int:
        return sum(c.total_tokens for c in self.calls)

    @property
    def total_prompt_tokens(self) -> int:
        return sum(c.prompt_tokens for c in self.calls)

    @property
    def total_cached_tokens(self) -> int:
        return sum(c.cached_prompt_tokens for c in self.calls)

    @property
    def cache_hit_rate(self) -> float:
        """Percentage of prompt tokens served from cache."""
        total_prompt = self.total_prompt_tokens
        if total_prompt == 0:
            return 0.0
        return round((self.total_cached_tokens / total_prompt) * 100, 1)

    @property
    def total_latency(self) -> float:
        return round(sum(c.latency_seconds for c in self.calls), 3)

    @property
    def avg_latency(self) -> float:
        if not self.calls:
            return 0.0
        return round(self.total_latency / len(self.calls), 3)

    def get_recent(self, n: int = 20) -> list[APICallRecord]:
        """Get the N most recent calls."""
        return list(reversed(self.calls[-n:]))

    def get_summary(self) -> dict:
        """Summary dict for display."""
        return {
            "total_calls": self.total_calls,
            "total_tokens": self.total_tokens_used,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_cached_tokens": self.total_cached_tokens,
            "cache_hit_rate": self.cache_hit_rate,
            "total_latency": self.total_latency,
            "avg_latency": self.avg_latency,
        }

    def clear(self):
        self.calls.clear()
