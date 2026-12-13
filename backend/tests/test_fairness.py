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
