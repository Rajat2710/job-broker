import pytest

from broker.models import Job, Node, SimState
from conftest import at


@pytest.mark.parametrize("order, launched", [("fair", 39), ("fcfs", 32)])
def test_starved_job_blocks_new_slots(make_engine, order, launched):
    # Seven refusals keep gpu-l blocked until minute 39.
    engine = make_engine(["no_capacity"] * 7)
    SimState.objects.create(pk=1, policy=order)
    engine.submit("speech", 8, 1, 20)
    engine.submit("vision", 1, 1, 20, at=at(32))
    engine.run_to_end()
    assert Node.objects.get(team="vision").launched_at == at(launched)
    assert Job.objects.get(team="speech").started_at == at(45)


def test_idle_node_stopped_at_limit(make_engine):
    engine = make_engine()
    SimState.objects.create(pk=1, max_nodes=1)
    engine.submit("vision", 1, 1, 1)
    engine.run_until(at(8))  # vision's node is idle and only 8 minutes old
    job, _ = engine.submit("speech", 1, 1, 20)
    assert Node.objects.get(team="vision").terminated_at == at(8)
    assert Node.objects.get(team="speech").launched_at == at(8)


def test_busy_node_is_never_stopped_for_the_limit(make_engine):
    engine = make_engine()
    SimState.objects.create(pk=1, max_nodes=1)
    engine.submit("vision", 1, 1, 60)
    engine.run_until(at(10))
    job, _ = engine.submit("speech", 1, 2, 20)
    assert (job.status, job.node) == ("queued", None)
    assert Node.objects.get().state == "ready"


def test_teams_never_share(make_engine):
    engine = make_engine(["no_capacity", "never", "ok", "no_capacity"])
    teams = ["vision", "speech", "nlp", "forecast"]
    for i in range(40):
        engine.submit(teams[i % 4], [1, 2, 4, 8][i % 3], i % 3, 20 + i, at=at(2 * i))
    engine.run_to_end()
    assert Job.objects.filter(status="succeeded").count() == 40
    for node in Node.objects.all():
        assert set(node.jobs.values_list("team", flat=True)) <= {node.team}
