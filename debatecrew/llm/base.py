"""Provider-neutral request/response types for the LLM layer."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel


class LLMError(RuntimeError):
    """Base class for errors the debate flow knows how to report."""


class TruncatedError(LLMError):
    """The model hit max_tokens before finishing (stop_reason == max_tokens / length)."""


class RefusalError(LLMError):
    """The model declined the request (stop_reason == refusal)."""

    def __init__(self, message: str, category: str | None = None):
        super().__init__(message)
        self.category = category


class BudgetExceededError(LLMError):
    """The monthly budget cap would be exceeded by another call."""


class ProviderConfigError(LLMError):
    """A provider is selected but has no key or base URL."""


@dataclass
class LLMRequest:
    model: str
    system: str
    messages: list[dict[str, str]]
    max_tokens: int = 4096
    effort: str | None = None
    json_schema: dict[str, Any] | None = None
    schema_name: str = "output"
    web_search_max_uses: int = 0
    tag: str = ""  # role tag for the ledger and the fake LLM, e.g. "debater:pro:opening"


@dataclass
class Citation:
    url: str
    title: str
    snippet: str


@dataclass
class LLMResult:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str = "end_turn"
    latency_ms: int = 0
    web_searches: int = 0
    citations: list[Citation] = field(default_factory=list)


class Provider(Protocol):
    name: str

    def complete(self, req: LLMRequest) -> LLMResult: ...


_UNSUPPORTED_KEYS = {
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "pattern",
    "default",
    "title",
}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema for structured outputs.

    Every object gets ``additionalProperties: false`` and every property is
    required; numeric/length constraints are stripped (they are still enforced
    by pydantic validation after the call).
    """
    schema = copy.deepcopy(model.model_json_schema())

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k in list(node):
                if k in _UNSUPPORTED_KEYS and not isinstance(node[k], dict):
                    node.pop(k)
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"].keys())
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    return schema
