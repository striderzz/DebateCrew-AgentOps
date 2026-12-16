"""Export finished debates as static JSON for the public, read-only dashboard.

    python -m debatecrew.showcase <debate-id> [<debate-id> ...]
    python -m debatecrew.showcase --all

The deployed site has no backend and no keys: it replays these files. Debates
made with the fake model are refused, so the public site only shows real runs,
and debates built from uploaded files are refused unless asked for, because
their evidence quotes private documents.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from sqlalchemy import desc

from . import events, service
from .config import ROOT
from .db import Debate, select, session

OUT_DIR = ROOT / "frontend" / "public" / "showcase"
EVALS_FILE = ROOT / "evals" / "results" / "latest.json"


class NotExportable(ValueError):
    pass


def _write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def bundle(row: Debate, *, include_uploads: bool = False, allow_fake: bool = False) -> dict[str, Any]:
    state = events.load_state(row.id)
    if state is None or state.status != "done" or state.verdict is None:
        raise NotExportable(f"{row.id}: not a finished debate")
    cost = service.cost_summary(row.id)
    models = [m for r in cost["by_role"].values() for m in r["models"]]
    if not allow_fake and any(m.startswith("fake") for m in [*models, state.verdict.judge_model]):
        raise NotExportable(f"{row.id}: made with the fake model")
    if not include_uploads and state.config and state.config.research == "uploads":
        raise NotExportable(f"{row.id}: built from uploaded files (pass --include-uploads to publish it)")
    public_state = state.model_dump(mode="json")
    if public_state.get("config"):
        public_state["config"]["upload_ids"] = []
    log = []
    for ev in events.events_after(row.id):
        data = json.loads(ev.payload_json)
        log.append({"type": ev.type, "data": data})
    return {"state": public_state, "cost": cost, "events": log}


def export(
    ids: list[str] | None = None,
    out: Path = OUT_DIR,
    *,
    include_uploads: bool = False,
    allow_fake: bool = False,
) -> tuple[list[str], list[str]]:
    """Write the showcase folder. `ids=None` means every exportable debate. Returns (written, skipped)."""
    with session() as s:
        rows = list(s.exec(select(Debate).order_by(desc(Debate.created_at))).all())
    if ids is not None:
        known = {r.id: r for r in rows}
        missing = [i for i in ids if i not in known]
        if missing:
            raise NotExportable(f"No such debate: {', '.join(missing)}")
        rows = [known[i] for i in ids]

    ready: list[tuple[Debate, dict[str, Any]]] = []
    skipped: list[str] = []
    for row in rows:
        try:
            ready.append((row, bundle(row, include_uploads=include_uploads, allow_fake=allow_fake)))
        except NotExportable as exc:
            if ids is not None:  # asked for by name: fail loudly instead of publishing a partial set
                raise
            skipped.append(str(exc))

    out.mkdir(parents=True, exist_ok=True)
    for old in [*out.glob("*.json"), *out.glob("*.md")]:
        old.unlink()
    index = []
    for row, data in ready:
        _write(out / f"{row.id}.json", data)
        (out / f"{row.id}.md").write_text(data["state"].get("memo") or "", encoding="utf-8")
        index.append(service.list_item(row))
    _write(out / "index.json", index)
    if EVALS_FILE.exists():
        _write(out / "evals.json", {"available": True, **json.loads(EVALS_FILE.read_text(encoding="utf-8"))})
    else:
        _write(out / "evals.json", {"available": False})
    return [row.id for row, _ in ready], skipped


def main() -> None:
    ap = argparse.ArgumentParser(description="Export finished debates for the public dashboard")
    ap.add_argument("ids", nargs="*", help="debate ids (from the History page URL)")
    ap.add_argument("--all", action="store_true", help="export every exportable debate")
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--include-uploads", action="store_true")
    ap.add_argument("--allow-fake", action="store_true", help="local testing only; never commit the output")
    args = ap.parse_args()
    if not args.ids and not args.all:
        ap.error("name at least one debate id, or pass --all")
    try:
        written, skipped = export(
            None if args.all else args.ids, args.out,
            include_uploads=args.include_uploads, allow_fake=args.allow_fake,
        )
    except NotExportable as exc:
        raise SystemExit(str(exc)) from None
    for line in skipped:
        print(f"skipped {line}")
    print(f"wrote {len(written)} debate(s) to {args.out}")


if __name__ == "__main__":
    main()
