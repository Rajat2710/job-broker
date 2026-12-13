"""Load a CSV of past jobs as arrivals in a new simulation."""

import csv
from datetime import datetime, timezone

from django.db import transaction

from broker.engine import Engine

PRIORITIES = {"low": 0, "normal": 1, "high": 2}


def load_trace(path, engine: Engine) -> tuple[int, list[str]]:
    """Resets the simulation first. Returns how many rows were loaded and why others were not."""
    with open(path, newline="", encoding="utf-8") as file:
        # Line 1 is the header.
        rows = [(line, row) for line, row in enumerate(csv.DictReader(file), start=2)]
    for _, row in rows:
        row["at"] = datetime.fromisoformat(row["submitted_at"]).astimezone(timezone.utc)

    rejected = []
    loaded = 0
    with transaction.atomic():
        engine.reset()
        for line, row in sorted(rows, key=lambda pair: pair[1]["at"]):
            gpus = int(row["gpus"])
            if gpus not in (1, 2, 4, 8):
                rejected.append(f"line {line}: gpus={gpus} (team {row['team']})")
                continue
            engine.submit(
                row["team"],
                gpus,
                PRIORITIES[row["priority"]],
                int(row["estimated_minutes"]),
                actual_minutes=int(row["actual_minutes"]),
                outcome=row["outcome"],
                at=row["at"],
            )
            loaded += 1
    return loaded, rejected
