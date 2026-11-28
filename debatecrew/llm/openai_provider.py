"""OpenAI and any OpenAI-compatible endpoint (custom ``base_url``) through the ``openai`` SDK."""

from __future__ import annotations

import time
from typing import Any

import openai

from .base import LLMRequest, LLMResult, ProviderConfigError, RefusalError, TruncatedError


class OpenAIProvider:
    def __init__(self, api_key: str, base_url: str | None = None, name: str = "openai",
                 client: Any | None = None):
        if client is None:
            if name == "custom" and not base_url:
                raise ProviderConfigError("Custom provider needs a base URL (Settings).")
            if name == "openai" and not api_key:
                raise ProviderConfigError("OPENAI_API_KEY is not set (add it to .env or Settings).")
        self.name = name
        self.client = client or openai.OpenAI(api_key=api_key or "not-needed", base_url=base_url or None,
                                              max_retries=3)

    def complete(self, req: LLMRequest) -> LLMResult:
        start = time.perf_counter()
        messages = [{"role": "system", "content": req.system}, *req.messages]
        params: dict[str, Any] = {"model": req.model, "messages": messages}
        # OpenAI's newer models take max_completion_tokens; compatible servers usually take max_tokens.
        if self.name == "openai":
            params["max_completion_tokens"] = req.max_tokens
        else:
            params["max_tokens"] = req.max_tokens
        if req.json_schema is not None:
            params["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": req.schema_name, "schema": req.json_schema, "strict": True},
            }
        resp = self.client.chat.completions.create(**params)
        choice = resp.choices[0]
        if getattr(choice.message, "refusal", None):
            raise RefusalError(f"{req.model} declined: {choice.message.refusal}")
        if choice.finish_reason == "length":
            raise TruncatedError(f"{req.model} hit max_tokens={req.max_tokens}")
        usage = resp.usage
        return LLMResult(
            text=(choice.message.content or "").strip(),
            model=resp.model or req.model,
            provider=self.name,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            stop_reason=choice.finish_reason or "stop",
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
