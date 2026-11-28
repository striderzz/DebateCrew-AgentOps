"""CrewAI ``BaseLLM`` adapter over our provider layer.

Every CrewAI agent in the crew talks to its model through this class, so one
place handles: the official SDK call, structured outputs, the stop_reason
checks, the budget cap and the token/cost ledger.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from crewai.llms.base_llm import BaseLLM
from pydantic import BaseModel, PrivateAttr

from . import ledger
from .base import LLMRequest, LLMResult, Provider, TruncatedError, strict_schema


def _to_messages(messages: str | list[dict[str, Any]]) -> tuple[str, list[dict[str, str]]]:
    """Split CrewAI's message list into a system prompt and alternating user/assistant turns."""
    if isinstance(messages, str):
        return "", [{"role": "user", "content": messages}]
    system_parts: list[str] = []
    out: list[dict[str, str]] = []
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content") or ""
        if isinstance(content, list):  # multimodal blocks -> keep the text parts
            content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
        if role == "system":
            system_parts.append(content)
            continue
        role = "assistant" if role == "assistant" else "user"
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": role, "content": content})
    if not out or out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": "Begin."})
    if out[-1]["role"] != "user":  # no assistant prefill on current Claude models
        out.append({"role": "user", "content": "Continue."})
    return "\n\n".join(system_parts), out


class CrewLLM(BaseLLM):
    """A CrewAI LLM bound to one provider, one role and one debate."""

    role_tag: str = ""
    debate_id: str | None = None
    max_tokens: int = 4096
    effort: str | None = None
    web_search_max_uses: int = 0
    budget_usd: float = 0.0

    _provider: Provider = PrivateAttr()
    _results: list[LLMResult] = PrivateAttr(default_factory=list)

    def __init__(self, provider: Provider, **data: Any):
        super().__init__(**data)
        self._provider = provider
        self._results = []

    @property
    def results(self) -> list[LLMResult]:
        return self._results

    def supports_function_calling(self) -> bool:
        return False

    def supports_stop_words(self) -> bool:
        return False

    def get_context_window_size(self) -> int:
        return 200_000

    def _complete(self, req: LLMRequest) -> LLMResult:
        ledger.ensure_budget(self.budget_usd)
        try:
            result = self._provider.complete(req)
        except TruncatedError:
            # One retry with double room; a second truncation is a real error.
            req.max_tokens *= 2
            result = self._provider.complete(req)
        self._results.append(result)
        ledger.record(result, role=self.role_tag.split(":")[0], debate_id=self.debate_id)
        return result

    def call(
        self,
        messages: str | list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        callbacks: list[Any] | None = None,
        available_functions: dict[str, Any] | None = None,
        from_task: Any | None = None,
        from_agent: Any | None = None,
        response_model: type[BaseModel] | None = None,
    ) -> str | Any:
        system, msgs = _to_messages(messages)
        req = LLMRequest(
            model=self.model,
            system=system,
            messages=msgs,
            max_tokens=self.max_tokens,
            effort=self.effort,
            web_search_max_uses=self.web_search_max_uses,
            tag=self.role_tag,
        )
        if response_model is not None:
            req.json_schema = strict_schema(response_model)
            req.schema_name = response_model.__name__
            result = self._complete(req)
            return response_model.model_validate(json.loads(result.text))
        return self._complete(req).text

    async def acall(self, messages: Any, tools: Any = None, callbacks: Any = None,
                    available_functions: Any = None, from_task: Any = None, from_agent: Any = None,
                    response_model: type[BaseModel] | None = None) -> str | Any:
        return await asyncio.to_thread(
            self.call, messages, tools, callbacks, available_functions, from_task, from_agent, response_model
        )
