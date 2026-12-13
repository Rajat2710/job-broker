from datetime import datetime, timedelta, timezone

import pytest

from broker import policy
from broker.models import Job

T0 = datetime(2025, 3, 3, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "waiting_gpus, team_nodes, expected",
    [(1, 0, "gpu-s"), (2, 0, "gpu-m"), (8, 0, "gpu-l"), (1, 2, "gpu-l"), (9, 0, "gpu-l")],
)
def test_node_size(waiting_gpus, team_nodes, expected):
    assert policy.node_size(waiting_gpus, team_nodes) == expected


def job(id, team="vision", priority=1, minute=0):
    return Job(id=id, team=team, priority=priority, submitted_at=T0 + timedelta(minutes=minute))


def next_id(jobs, usage=None, minute=10, order="fair"):
    return policy.next_job(jobs, usage or {}, T0 + timedelta(minutes=minute), order).id


def test_high_first():
    assert next_id([job(1, minute=0), job(2, priority=2, minute=1)]) == 2


def test_fewer_gpus_first():
    assert next_id([job(1, "vision"), job(2, "speech", minute=1)], {"vision": 4}) == 2


def test_fcfs_ignores_priority():
    assert next_id([job(1, minute=0), job(2, priority=2, minute=1)], order="fcfs") == 1


def test_starved_job_first():
    waited = job(1, priority=0, minute=0)
    fresh = job(2, priority=2, minute=30)
    assert next_id([waited, fresh], minute=31) == 1
    assert next_id([waited, fresh], minute=30) == 2
