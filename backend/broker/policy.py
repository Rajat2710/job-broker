"""Queue order and node size. No database, no clock."""

from datetime import datetime, timedelta

from broker.billing import NODE_TYPES


def node_size(waiting_gpus: int, team_nodes: int) -> str:
    """P2: smallest type that holds the demand; gpu-l for big demand or a busy team."""
    if team_nodes >= 2 or waiting_gpus > 8:
        return "gpu-l"
    return next(name for name, (gpus, _) in NODE_TYPES.items() if gpus >= waiting_gpus)


def is_starved(job, now: datetime) -> bool:
    """P5: waiting over 30 minutes."""
    return now - job.submitted_at > timedelta(minutes=30)


def next_job(candidates: list, usage: dict[str, int], now: datetime, policy: str):
    """P5: starved jobs first. D2: then priority, then the team using fewest GPUs, then oldest. "fcfs" is arrival order."""

    def key(job):
        if policy == "fcfs":
            return (job.submitted_at, job.id)
        return (not is_starved(job, now), -job.priority, usage.get(job.team, 0), job.submitted_at, job.id)

    return min(candidates, key=key)
