"""Build a provider for a role from Settings."""

from __future__ import annotations

import os

from ..config import RoleModel, Settings
from .anthropic_provider import AnthropicProvider
from .base import Provider, ProviderConfigError
from .fake import FakeProvider
from .openai_provider import OpenAIProvider

# DEBATECREW_FAKE_LATENCY_MS slows the fake LLM down so a keyless demo streams visibly.
_FAKE = FakeProvider(latency_ms=int(os.getenv("DEBATECREW_FAKE_LATENCY_MS", "0")))


def build_provider(rm: RoleModel, settings: Settings) -> Provider:
    if rm.provider == "fake":
        return _FAKE
    if rm.provider == "anthropic":
        return AnthropicProvider(settings.anthropic_api_key)
    if rm.provider == "openai":
        return OpenAIProvider(settings.openai_api_key, name="openai")
    if rm.provider == "custom":
        return OpenAIProvider(settings.custom_api_key, base_url=settings.custom_base_url, name="custom")
    raise ProviderConfigError(f"Unknown provider: {rm.provider}")
