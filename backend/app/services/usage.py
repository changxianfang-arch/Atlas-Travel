"""Per-request counters. Only provider usage is counted, never prompt text."""

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import perf_counter
from uuid import uuid4

_write_lock = Lock()
LOG = Path(__file__).resolve().parents[2] / "runtime" / "usage.jsonl"


class Meter:
    def __init__(self, operation="plan"):
        self.operation = operation
        self.id = uuid4().hex
        self.start = perf_counter()
        self.calls = []
        self.lock = Lock()

    @contextmanager
    def call(self, role):
        started = perf_counter()
        row = dict(role=role, ok=False, input=None, output=None, total=None)

        def capture(usage):
            if not usage:
                return
            values = [
                getattr(usage, k, None)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            ]
            if all(type(x) is int and x >= 0 for x in values[:2]):
                row.update(
                    input=values[0],
                    output=values[1],
                    total=values[2]
                    if type(values[2]) is int and values[2] >= sum(values[:2])
                    else sum(values[:2]),
                )

        try:
            yield capture
            row["ok"] = True
        finally:
            row["ms"] = round((perf_counter() - started) * 1000)
            with self.lock:
                self.calls.append(row)

    def summary(self):
        with self.lock:
            rows = list(self.calls)
        known = [r for r in rows if r["total"] is not None]
        totals = {
            k: sum(r[k] for r in known) if known or not rows else None
            for k in ("input", "output", "total")
        }
        return dict(
            request_id=self.id,
            operation=self.operation,
            ms=round((perf_counter() - self.start) * 1000),
            calls=rows,
            missing=len(rows) - len(known),
            **totals,
        )

    def save(self, ok):
        data = self.summary()
        try:
            with _write_lock:
                LOG.parent.mkdir(exist_ok=True)
                with LOG.open("a", encoding="utf8") as f:
                    f.write(
                        json.dumps(
                            dict(
                                at=datetime.now(timezone.utc).isoformat(),
                                model=os.getenv("LLM_MODEL_ID", ""),
                                ok=ok,
                                **data,
                            )
                        )
                        + "\n"
                    )
        except OSError:
            pass
        return data
