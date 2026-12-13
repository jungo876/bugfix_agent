"""Writes each run's trajectory to disk so you can inspect what the agent did.

runs/<run-id>/
  trajectory.jsonl   one JSON object per step (model text, tool calls, results, cost)
  result.json        final status, usage, cost, summary
  fix.patch          the diff the agent produced
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _jsonable(obj: Any) -> Any:
    try:
        json.dumps(obj)
        return obj
    except TypeError:
        return str(obj)


class Tracer:
    def __init__(self, run_dir: Path | None):
        self.run_dir = Path(run_dir) if run_dir else None
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            (self.run_dir / "trajectory.jsonl").write_text("", encoding="utf-8")

    def log(self, record: dict) -> None:
        if not self.run_dir:
            return
        with open(self.run_dir / "trajectory.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=_jsonable, ensure_ascii=False) + "\n")

    def write_meta(self, meta: dict) -> None:
        if self.run_dir:
            (self.run_dir / "meta.json").write_text(json.dumps(meta, indent=2, default=_jsonable), encoding="utf-8")

    def finish(self, result) -> None:
        if not self.run_dir:
            return
        (self.run_dir / "result.json").write_text(
            json.dumps(result.to_dict(), indent=2, default=_jsonable), encoding="utf-8")
        (self.run_dir / "fix.patch").write_text(result.diff or "", encoding="utf-8", newline="")
