"""LLM client. Points at OmniRoute's OpenAI-compatible endpoint by default,
but works with any OpenAI-compatible gateway (OpenRouter, Ollama, LM Studio, etc.)
by overriding LLM_BASE_URL and LLM_API_KEY in .env.
"""
import os
import asyncio
from dataclasses import dataclass, field
from typing import Any
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type
from openai import RateLimitError, APIError

# ---- Model routing per agent role ---------------------------------------
# These slugs match OmniRoute's free nodes shown in your Provider Topology.
# Override any of them with env vars (MODEL_TRIAGE, MODEL_SCORER, ...).
_DEFAULTS = {
    "triage":  "gemini-3.1-flash-lite",     # cheap, fast — bulk filter
    "scorer":  "gemini-3.1-pro-preview",    # stronger reasoning on survivors
    "resume":  "gemini-3.1-pro-preview",    # writer
    "cover":   "gemini-3.1-pro-preview",
    "vision":  "gemini-3.1-pro-preview",    # multimodal if you ever need it
}

MODELS = {role: os.environ.get(f"MODEL_{role.upper()}", slug) for role, slug in _DEFAULTS.items()}

# Fallback chain. OmniRoute routes to the first available free provider.
# You can set these to any slug from your dashboard.
FALLBACKS = {
    "triage":  [MODELS["triage"], "deepseek-v4-flash", "gemini-3-flash-preview"],
    "scorer":  [MODELS["scorer"], "deepseek-v4-flash", "mistral-large-4"],
    "resume":  [MODELS["resume"], "deepseek-v4-flash", "mistral-large-4"],
    "cover":   [MODELS["cover"], "deepseek-v4-flash", "mistral-large-4"],
    "vision":  [MODELS["vision"], "gemini-3-flash-preview"],
}


@dataclass
class Router:
    api_key: str
    base_url: str = "http://localhost:8080/v1"   # OmniRoute default
    app_name: str = "ai_intern_find"

    # Internal state set in __post_init__; declared here for the type checker.
    _client: AsyncOpenAI = field(init=False)
    _sem: asyncio.Semaphore = field(init=False)
    _use_json_mode: bool = field(init=False, default=True)

    def __post_init__(self):
        self._client = AsyncOpenAI(
            api_key=self.api_key or "sk-no-key-needed",
            base_url=self.base_url,
            default_headers={"X-Title": self.app_name},
        )
        # Free tiers rate-limit hard. Keep concurrency low.
        self._sem = asyncio.Semaphore(int(os.environ.get("LLM_CONCURRENCY", "4")))
        self._use_json_mode = os.environ.get("LLM_JSON_MODE", "1") not in ("0", "false", "False")

    @classmethod
    def from_env(cls) -> "Router":
        base = os.environ.get("LLM_BASE_URL", "http://localhost:8080/v1")
        key = os.environ.get("LLM_API_KEY", "sk-no-key-needed")
        return cls(
            api_key=key,
            base_url=base,
            app_name=os.environ.get("LLM_APP_NAME", "ai_intern_find"),
        )

    @retry(
        stop=stop_after_attempt(4),
        wait=wait_exponential_jitter(initial=1, max=20),
        retry=retry_if_exception_type((RateLimitError, APIError)),
        reraise=True,
    )
    async def chat(
        self,
        role: str,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> str:
        """Single chat call for a named role. Returns the assistant text."""
        async with self._sem:
            # OmniRoute accepts the standard OpenAI payload. "models" fallback list
            # is OpenRouter-specific; OmniRoute does its own routing via Auto mode.
            kwargs: dict[str, Any] = {
                "model": MODELS[role],
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user",   "content": user},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode and self._use_json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            try:
                resp = await self._client.chat.completions.create(**kwargs)
            except Exception as e:
                # If json_mode trips the gateway, fall back to plain text once.
                if "response_format" in kwargs and "response_format" in str(e).lower():
                    kwargs.pop("response_format", None)
                    resp = await self._client.chat.completions.create(**kwargs)
                else:
                    raise
            return resp.choices[0].message.content or ""
