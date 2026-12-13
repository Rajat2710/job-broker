"""Cost per team."""

import math
from datetime import datetime, timedelta
from decimal import Decimal

from broker.billing import NODE_TYPES, billed_seconds, node_cost
from broker.models import Node


def overlap_seconds(start: datetime, end: datetime, lo: datetime, hi: datetime) -> int:
    """Seconds that start..end and lo..hi have in common."""
    return max(int((min(end, hi) - max(start, lo)).total_seconds()), 0)


def costs(start: datetime, end: datetime, now: datetime) -> list[dict]:
    """Cost, busy and idle cost and GPU-hours per team, counting only the window start..end."""
    teams = {}
    for node in Node.objects.filter(launched_at__lt=end).prefetch_related("jobs"):
        if node.terminated_at:
            # The 10-minute minimum can make the bill end after the node was stopped.
            seconds = billed_seconds(node.launched_at, node.terminated_at)
            billed_end = node.launched_at + timedelta(seconds=seconds)
        else:
            billed_end = now
        lo, hi = max(node.launched_at, start), min(billed_end, end)
        seconds = overlap_seconds(node.launched_at, billed_end, lo, hi)
        if seconds == 0:
            continue

        busy = sum(  # GPU-seconds
            job.gpus * overlap_seconds(job.started_at, job.finished_at or now, lo, hi)
            for job in node.jobs.all()
            if job.started_at
        )
        cost = node_cost(node.node_type, seconds)
        busy_cost = cost * busy / (NODE_TYPES[node.node_type][0] * seconds)

        # D5: a node that never became ready is nobody's fault, so it is "overhead".
        team = "overhead" if node.never_ready and node.terminated_at else node.team
        row = teams.setdefault(
            team,
            {"team": team, "gpu_hours": Decimal(0), "cost": Decimal(0),
             "busy_cost": Decimal(0), "idle_cost": Decimal(0)},
        )
        row["gpu_hours"] += Decimal(busy) / 3600
        row["cost"] += cost
        row["busy_cost"] += busy_cost
        row["idle_cost"] += cost - busy_cost
    return [teams[team] for team in sorted(teams)]


def percentile(values: list, p: int):
    """Nearest rank: the smallest value that at least p% of the values do not exceed."""
    ordered = sorted(values)
    return ordered[math.ceil(p * len(ordered) / 100) - 1]


def wait_stats(jobs) -> dict:
    """Wait in minutes per team, from submit to start. Jobs that never started are left out."""
    waits = {}
    for job in jobs:
        if job.started_at:
            minutes = (job.started_at - job.submitted_at).total_seconds() / 60
            waits.setdefault(job.team, []).append(minutes)
    return {
        team: {
            "p50": percentile(values, 50),
            "p90": percentile(values, 90),
            "p95": percentile(values, 95),
            "max": max(values),
            "within_10": sum(value <= 10 for value in values) / len(values),
        }
        for team, values in sorted(waits.items())
    }
