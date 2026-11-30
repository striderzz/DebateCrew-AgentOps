"""Runtime settings.

Keys and model choices come from two places, in this order:
1. ``config.local.json`` (written by the dashboard Settings page, gitignored)
2. environment variables / ``.env``

Keys are never returned to the API unmasked.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# CrewAI prints emoji to the console; a Windows cp1252 console would raise on them.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (getattr(_stream, "encoding", "") or "").lower() != "utf-8":
        _stream.reconfigure(encoding="utf-8", errors="replace")

# No CrewAI telemetry or hosted tracing: debate content stays on this machine.
for _k, _v in (("CREWAI_DISABLE_TELEMETRY", "true"), ("CREWAI_TRACING_ENABLED", "false"),
               ("OTEL_SDK_DISABLED", "true")):
    os.environ.setdefault(_k, _v)

CONFIG_PATH = Path(os.getenv("DEBATECREW_CONFIG", ROOT / "config.local.json"))
DB_PATH = Path(os.getenv("DEBATECREW_DB", ROOT / "data" / "debatecrew.db"))

ROLES = ("researcher", "debater", "judge", "panel_judge")


class RoleModel(BaseModel):
    provider: str = "anthropic"  # anthropic | openai | custom | fake
    model: str


DEFAULT_MODELS: dict[str, RoleModel] = {
    "researcher": RoleModel(provider="anthropic", model="claude-sonnet-5-5"),
    "debater": RoleModel(provider="anthropic", model="claude-haiku-5-5"),
    "judge": RoleModel(provider="anthropic", model="claude-fable-5-2"),
    "panel_judge": RoleModel(provider="openai", model="gpt-5-mini"),
}


class Settings(BaseModel):
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    custom_base_url: str = ""
    custom_api_key: str = ""
    monthly_budget_usd: float = 40.0
    models: dict[str, RoleModel] = Field(default_factory=lambda: dict(DEFAULT_MODELS))

    def key_for(self, provider: str) -> str:
        return {
            "anthropic": self.anthropic_api_key,
            "openai": self.openai_api_key,
            "custom": self.custom_api_key,
        }.get(provider, "")


_lock = threading.Lock()


def _env_settings() -> Settings:
    s = Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        custom_base_url=os.getenv("CUSTOM_LLM_BASE_URL", ""),
        custom_api_key=os.getenv("CUSTOM_LLM_API_KEY", ""),
        monthly_budget_usd=float(os.getenv("MONTHLY_BUDGET_USD", "40")),
    )
    if os.getenv("DEBATECREW_FAKE_LLM") == "1":
        s.models = {r: RoleModel(provider="fake", model=f"fake-{r}") for r in ROLES}
    return s


def load_settings() -> Settings:
    base = _env_settings()
    if not CONFIG_PATH.exists():
        return base
    with _lock:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8") or "{}")
    merged = base.model_dump()
    for k, v in data.items():
        if k == "models":
            for role, rm in (v or {}).items():
                if role in ROLES:
                    merged["models"][role] = rm
        elif v not in ("", None):
            merged[k] = v
    return Settings.model_validate(merged)


def save_settings(update: dict) -> Settings:
    """Persist a partial update. Empty key strings mean "keep the current value"."""
    with _lock:
        current = {}
        if CONFIG_PATH.exists():
            current = json.loads(CONFIG_PATH.read_text(encoding="utf-8") or "{}")
        for k, v in update.items():
            if k == "models":
                current.setdefault("models", {}).update(v)
            elif k.endswith("_api_key") and not v:
                continue
            else:
                current[k] = v
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return load_settings()


KEY_FIELDS = {
    "anthropic": ("anthropic_api_key", "ANTHROPIC_API_KEY"),
    "openai": ("openai_api_key", "OPENAI_API_KEY"),
    "custom": ("custom_api_key", "CUSTOM_LLM_API_KEY"),
}


def clear_key(provider: str) -> Settings:
    """Remove a key saved from the Settings page. A key in .env is not touched."""
    field, _ = KEY_FIELDS[provider]
    with _lock:
        if CONFIG_PATH.exists():
            current = json.loads(CONFIG_PATH.read_text(encoding="utf-8") or "{}")
            current.pop(field, None)
            if provider == "custom":
                current.pop("custom_base_url", None)
            CONFIG_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return load_settings()


def key_source(provider: str) -> str:
    """Where the active key comes from: "settings", "env" or ""."""
    field, env = KEY_FIELDS[provider]
    if CONFIG_PATH.exists():
        with _lock:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8") or "{}")
        if data.get(field):
            return "settings"
    return "env" if os.getenv(env) else ""


def mask(key: str) -> str:
    if not key:
        return ""
    return f"{'•' * 8}{key[-4:]}" if len(key) > 8 else "•" * 8
