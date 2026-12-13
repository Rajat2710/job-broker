import pytest

from broker.cloud import FakeCloud
from broker.engine import Engine
from broker.models import Event, Job, Node, SimState
from conftest import at


def new_engine():
    return Engine(FakeCloud(seed=1, never_ready_rate=0.2, burst_rate=0.2))


def submit_jobs(engine):
    teams = ["vision", "speech", "nlp"]
    for i in range(20):
        engine.submit(teams[i % 3], [1, 2, 4, 8][i % 4], i % 3, 10 + i, at=at(3 * i))


def record():
    jobs = list(Job.objects.order_by("submitted_at").values_list("started_at", "finished_at"))
    nodes = Node.objects.order_by("launched_at", "team", "node_type", "terminated_at")
    return jobs, list(nodes.values_list("team", "node_type", "launched_at", "terminated_at"))


@pytest.mark.django_db
def test_split_run_equals_single_run():
    engine = new_engine()
    submit_jobs(engine)
    engine.run_to_end()
    single = record()

    for model in (Event, Job, Node, SimState):
        model.objects.all().delete()
    engine = new_engine()
    submit_jobs(engine)
    engine.run_until(at(30))
    assert Event.objects.filter(done=False).exists()
    new_engine().run_to_end()  # a restart: new objects, only the database is kept

    assert record() == single
