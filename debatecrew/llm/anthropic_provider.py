"""Claude through the official ``anthropic`` SDK."""

from __future__ import annotations

import time
from typing import Any

import anthropic

from .base import Citation, LLMRequest, LLMResult, ProviderConfigError, RefusalError, TruncatedError

# Models that accept the server-side refusal fallback (beta). On a policy
# decline the API re-runs the request on a fallback model inside the same call.
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_MAX_PAUSE_CONTINUES = 3


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, client: Any | None = None):
        if not api_key and client is None:
            raise ProviderConfigError("ANTHROPIC_API_KEY is not set (add it to .env or Settings).")
        self.client = client or anthropic.Anthropic(api_key=api_key, max_retries=3)

    def _params(self, req: LLMRequest, messages: list[dict[str, Any]]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": req.model,
            "max_tokens": req.max_tokens,
            "system": req.system,
            "messages": messages,
        }
        output_config: dict[str, Any] = {}
        if req.effort:
            output_config["effort"] = req.effort
        if req.json_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": req.json_schema}
        if output_config:
            params["output_config"] = output_config
        if req.web_search_max_uses:
            params["tools"] = [
                {"type": "web_search_20260209", "name": "web_search", "max_uses": req.web_search_max_uses}
            ]
        return params

    def complete(self, req: LLMRequest) -> LLMResult:
        start = time.perf_counter()
        messages: list[dict[str, Any]] = [dict(m) for m in req.messages]
        use_fallback = req.model in _FALLBACK_MODELS
        in_tok = out_tok = searches = 0
        text_parts: list[str] = []
        citations: list[Citation] = []
        final = None

        for _ in range(_MAX_PAUSE_CONTINUES + 1):
            params = self._params(req, messages)
            if use_fallback:
                stream_ctx = self.client.beta.messages.stream(
                    betas=[_FALLBACK_BETA], fallbacks="default", **params
                )
            else:
                stream_ctx = self.client.messages.stream(**params)
            with stream_ctx as stream:
                final = stream.get_final_message()

            usage = final.usage
            in_tok += (usage.input_tokens or 0) + (getattr(usage, "cache_read_input_tokens", 0) or 0)
            in_tok += getattr(usage, "cache_creation_input_tokens", 0) or 0
            out_tok += usage.output_tokens or 0
            stu = getattr(usage, "server_tool_use", None)
            searches += (getattr(stu, "web_search_requests", 0) or 0) if stu else 0

            for block in final.content:
                if block.type == "text":
                    text_parts.append(block.text)
                    for c in getattr(block, "citations", None) or []:
                        url = getattr(c, "url", None)
                        if url:
                            citations.append(
                                Citation(url=url, title=getattr(c, "title", "") or url,
                                         snippet=getattr(c, "cited_text", "") or "")
                            )

            if final.stop_reason == "pause_turn":
                # Server tool loop paused; send the partial turn back to continue it.
                messages = [*req.messages, {"role": "assistant", "content": final.content}]
                continue
            break

        assert final is not None
        if final.stop_reason == "refusal":
            details = getattr(final, "stop_details", None)
            raise RefusalError(
                f"{req.model} declined the request",
                category=getattr(details, "category", None) if details else None,
            )
        if final.stop_reason == "max_tokens":
            raise TruncatedError(f"{req.model} hit max_tokens={req.max_tokens}")

        return LLMResult(
            text="".join(text_parts).strip(),
            model=getattr(final, "model", req.model),
            provider=self.name,
            input_tokens=in_tok,
            output_tokens=out_tok,
            stop_reason=final.stop_reason or "end_turn",
            latency_ms=int((time.perf_counter() - start) * 1000),
            web_searches=searches,
            citations=citations,
        )
