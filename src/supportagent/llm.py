"""Minimal client for any OpenAI-compatible chat completions endpoint.

Works with OpenAI, Azure OpenAI (via a compatible gateway), Groq, Together,
OpenRouter, or a local Ollama / vLLM server. Uses only the standard library so
the project installs nothing on a client's locked-down machine.

Configure with environment variables:
    LLM_BASE_URL   e.g. https://api.openai.com/v1  or  http://localhost:11434/v1
    LLM_API_KEY    (not needed for local Ollama)
    LLM_MODEL      e.g. gpt-4o-mini, llama-3.1-8b-instant, qwen2.5:7b
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class LLMError(RuntimeError):
    pass


@dataclass
class LLMConfig:
    base_url: str
    model: str
    api_key: str = ""
    timeout_s: float = 30.0
    max_retries: int = 2
    temperature: float = 0.0

    @classmethod
    def from_env(cls) -> "LLMConfig":
        base = os.environ.get("LLM_BASE_URL", "").rstrip("/")
        model = os.environ.get("LLM_MODEL", "")
        if not base or not model:
            raise LLMError("Set LLM_BASE_URL and LLM_MODEL (see .env.example) or use --provider rules")
        return cls(base_url=base, model=model, api_key=os.environ.get("LLM_API_KEY", ""))


class ChatClient:
    def __init__(self, config: LLMConfig):
        self.config = config
        self.calls = 0
        self.total_latency_s = 0.0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def complete(self, messages: list[dict[str, str]], json_mode: bool = False) -> str:
        body: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        last_err: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            req = urllib.request.Request(
                f"{self.config.base_url}/chat/completions",
                data=json.dumps(body).encode(),
                headers=headers,
                method="POST",
            )
            start = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                    payload = json.loads(resp.read().decode())
                self.calls += 1
                self.total_latency_s += time.perf_counter() - start
                usage = payload.get("usage") or {}
                self.prompt_tokens += usage.get("prompt_tokens", 0)
                self.completion_tokens += usage.get("completion_tokens", 0)
                return payload["choices"][0]["message"]["content"] or ""
            except urllib.error.HTTPError as e:
                last_err = e
                # Retry only on rate limits and server errors.
                if e.code not in (429, 500, 502, 503, 504):
                    detail = e.read().decode(errors="replace")[:300]
                    raise LLMError(f"HTTP {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as e:
                last_err = e
            time.sleep(min(2 ** attempt, 8))
        raise LLMError(f"LLM call failed after retries: {last_err}")

    def stats(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "avg_latency_s": round(self.total_latency_s / self.calls, 3) if self.calls else None,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating ```json fences or stray prose."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in model output")
    return json.loads(text[start : end + 1])
