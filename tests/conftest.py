import os
import sys
from pathlib import Path

import pytest

# Keyless by default: every role uses the fake LLM and nothing touches a real API.
os.environ["DEBATECREW_FAKE_LLM"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("OPENAI_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    from debatecrew import config, db

    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.local.json")
    db.use_database(f"sqlite:///{tmp_path / 'test.db'}")
    yield
    db.use_database(None)


@pytest.fixture
def fake_settings():
    from debatecrew.config import load_settings

    return load_settings()


@pytest.fixture
def cfg():
    from debatecrew.schemas import DebateConfig

    return DebateConfig(motion="A small team should adopt Postgres over MongoDB", rounds=3)
