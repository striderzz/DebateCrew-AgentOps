"""End-to-end with the fake LLM: the CrewAI Flow, persistence, SSE and the API."""

import time

from fastapi.testclient import TestClient

from debatecrew import service
from debatecrew.llm import ledger
from debatecrew.schemas import DebateConfig


def test_full_debate_flow(cfg, fake_settings):
    debate_id = service.create_debate(cfg)
    state = service.run_debate(debate_id, cfg, fake_settings)

    assert state.status == "done", state.error
    assert len(state.sources) == 3
    assert [t.id for t in state.turns] == ["r1-pro", "r1-con", "r2-pro", "r2-con", "r3-pro", "r3-con"]
    assert state.turns[0].cited == ["S1", "S3"]
    # The fake judge rewards the better-sourced side, so the verdict must survive the swap.
    assert state.verdict.winner == "pro"
    assert state.bias.swap_consistent is True and state.bias.swap_winner == "pro"
    assert {f.turn_id for f in state.verdict.claim_flags} >= {"r1-pro", "r1-con"}
    assert "# Decision memo" in state.memo and "Position-swap check" in state.memo

    roles = sorted({r.role for r in ledger.debate_costs(debate_id)})
    assert roles == ["debater", "judge", "research"]
    assert len(ledger.debate_costs(debate_id)) == 1 + 6 + 2


def test_panel_and_no_research(fake_settings):
    cfg = DebateConfig(motion="Remote work raises productivity", rounds=2, research="none",
                       position_swap=False, judge_panel=True)
    state = service.run_debate(service.create_debate(cfg), cfg, fake_settings)
    assert state.status == "done", state.error
    assert state.sources == [] and len(state.turns) == 4
    assert state.bias.swap_consistent is None
    assert len(state.bias.panel) == 1 and state.bias.panel_agreement is not None


def test_errors_are_reported_not_raised(cfg, fake_settings, monkeypatch):
    from debatecrew.llm.base import BudgetExceededError

    def boom(*a, **k):
        raise BudgetExceededError("Monthly budget reached")

    monkeypatch.setattr(ledger, "ensure_budget", boom)
    state = service.run_debate(service.create_debate(cfg), cfg, fake_settings)
    assert state.status == "error" and "budget" in state.error.lower()


def _wait_done(client, debate_id, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        st = client.get(f"/api/debates/{debate_id}").json()["state"]
        if st["status"] in ("done", "error"):
            return st
        time.sleep(0.2)
    raise AssertionError("debate did not finish")


def test_api_end_to_end():
    from debatecrew.api import app

    client = TestClient(app)
    assert client.get("/api/health").json()["ok"]

    est = client.post("/api/estimate", json={"motion": "Bats are blind, says the motion", "rounds": 3}).json()
    assert est["lines"] and not est["from_history"]

    r = client.post("/api/debates", json={"motion": "A seed-stage startup should build a monolith", "rounds": 2})
    debate_id = r.json()["id"]
    st = _wait_done(client, debate_id)
    assert st["status"] == "done"

    with client.stream("GET", f"/api/debates/{debate_id}/events") as resp:
        body = "".join(resp.iter_text())
    for ev in ("event: created", "event: sources", "event: turn", "event: verdict", "event: bias", "event: done"):
        assert ev in body

    memo = client.get(f"/api/debates/{debate_id}/memo.md")
    assert memo.status_code == 200 and memo.text.startswith("# Decision memo")

    items = client.get("/api/debates").json()
    assert items[0]["id"] == debate_id and items[0]["winner"] in ("pro", "con", "tie")
    assert client.get("/api/debates/nope").status_code == 404


def test_settings_are_masked_and_keys_kept():
    from debatecrew.api import app

    client = TestClient(app)
    out = client.put("/api/settings", json={"anthropic_api_key": "sk-ant-secret-1234", "monthly_budget_usd": 25})
    body = out.json()
    assert body["anthropic_api_key"].endswith("1234") and "secret" not in body["anthropic_api_key"]
    assert body["monthly_budget_usd"] == 25
    # An empty key in a later save keeps the stored one.
    body = client.put("/api/settings", json={"anthropic_api_key": ""}).json()
    assert body["anthropic_api_key"].endswith("1234")
    assert client.post("/api/settings/test", json={"provider": "openai"}).json()["ok"] is False


def test_upload_and_upload_debate(fake_settings):
    from debatecrew.api import app

    client = TestClient(app)
    r = client.post("/api/uploads", files={"file": ("notes.md", b"Postgres has strong joins.\n\nMongo is flexible.")})
    assert r.status_code == 200
    uid = r.json()["id"]
    assert client.post("/api/uploads", files={"file": ("x.exe", b"MZ")}).status_code == 400

    cfg = DebateConfig(motion="Use Postgres over MongoDB for our app", rounds=2, research="uploads",
                       upload_ids=[uid], position_swap=False)
    state = service.run_debate(service.create_debate(cfg), cfg, fake_settings)
    assert state.status == "done" and state.sources and state.sources[0].origin == "upload"


def test_key_is_checked_before_it_is_saved(monkeypatch):
    from debatecrew import api as api_mod
    from debatecrew.api import app

    client = TestClient(app)
    monkeypatch.setattr(api_mod, "_check_key", lambda p, k, b: {"ok": False, "message": "AuthenticationError: invalid"})
    r = client.post("/api/settings/keys/anthropic", json={"provider": "anthropic", "api_key": "sk-ant-bad-0000"}).json()
    assert r["saved"] is False and r["settings"]["anthropic_api_key"] == ""

    seen = {}

    def good(p, k, b):
        seen["key"] = k
        return {"ok": True, "message": "Connected"}

    monkeypatch.setattr(api_mod, "_check_key", good)
    body = {"provider": "anthropic", "api_key": " sk-ant-good-9876 "}
    r = client.post("/api/settings/keys/anthropic", json=body).json()
    assert r["saved"] is True and seen["key"] == "sk-ant-good-9876"
    assert r["settings"]["anthropic_api_key"].endswith("9876") and "good" not in r["settings"]["anthropic_api_key"]
    assert r["settings"]["key_sources"]["anthropic"] == "settings"

    out = client.delete("/api/settings/keys/anthropic").json()
    assert out["anthropic_api_key"] == "" and out["key_sources"]["anthropic"] == ""
    assert client.post("/api/settings/keys/nope", json={"provider": "nope"}).status_code == 400
