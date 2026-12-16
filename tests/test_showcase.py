import json

import pytest

from debatecrew import service, showcase
from debatecrew.schemas import DebateConfig

MOTION = "Small teams should choose Postgres over MongoDB"


def _run(**kw) -> str:
    return service.start_debate(DebateConfig(motion=MOTION, rounds=2, research="web", **kw), background=False)


def test_fake_debates_are_never_published_by_default(tmp_path):
    debate_id = _run()
    with pytest.raises(showcase.NotExportable, match="fake model"):
        showcase.export([debate_id], tmp_path)
    written, skipped = showcase.export(None, tmp_path)
    assert written == [] and "fake model" in skipped[0]
    assert json.loads((tmp_path / "index.json").read_text(encoding="utf-8")) == []


def test_export_writes_what_the_static_dashboard_reads(tmp_path):
    debate_id = _run()
    written, _ = showcase.export([debate_id], tmp_path, allow_fake=True)
    assert written == [debate_id]
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert index[0]["motion"] == MOTION and index[0]["winner"] in ("pro", "con", "tie")
    data = json.loads((tmp_path / f"{debate_id}.json").read_text(encoding="utf-8"))
    types = [e["type"] for e in data["events"]]
    assert types[0] == "created" and types[-1] == "done" and "verdict" in types
    assert data["cost"]["calls"] > 0
    assert (tmp_path / f"{debate_id}.md").read_text(encoding="utf-8").startswith("#")
    assert "api_key" not in (tmp_path / f"{debate_id}.json").read_text(encoding="utf-8")


def test_unfinished_and_unknown_debates_are_refused(tmp_path):
    with pytest.raises(showcase.NotExportable, match="not a finished debate"):
        showcase.export([service.create_debate(DebateConfig(motion=MOTION))], tmp_path, allow_fake=True)
    with pytest.raises(showcase.NotExportable, match="No such debate"):
        showcase.export(["nope"], tmp_path)
