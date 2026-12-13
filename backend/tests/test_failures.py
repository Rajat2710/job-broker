import pytest

from broker.engine import AlreadyFinished
from broker.models import Job, Node, SimState
from conftest import at


def test_capacity_backoff(make_engine):
    engine = make_engine(["no_capacity", "no_capacity"])
    job, _ = engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    job.refresh_from_db()
    assert Node.objects.get().launched_at == at(3)
    assert job.started_at == at(9)
    assert SimState.objects.get().blocked == {}


def test_a_refused_node_type_is_not_tried_again_before_the_retry_time(make_engine):
    engine = make_engine(["no_capacity"])
    engine.submit("vision", 1, 1, 20)
    engine.submit("speech", 1, 1, 20)
    assert SimState.objects.get().launch_attempts == 1
    assert not Node.objects.exists()


def test_never_ready(make_engine):
    engine = make_engine(["never"])
    job, _ = engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    job.refresh_from_db()
    first, second = Node.objects.order_by("id")
    assert (first.never_ready, first.terminated_at) == (True, at(15))
    assert (second.launched_at, job.node, job.started_at) == (at(15), second, at(21))


def test_cancel_queued(make_engine):
    engine = make_engine()
    job, _ = engine.submit("vision", 1, 1, 20)
    engine.cancel(job.id)
    engine.run_to_end()
    job.refresh_from_db()
    assert (job.status, job.started_at) == ("cancelled", None)
    assert Node.objects.get().state == "terminated"


def test_cancel_running(make_engine):
    engine = make_engine()
    job, _ = engine.submit("vision", 1, 1, 20)
    engine.run_until(at(10))
    engine.cancel(job.id)
    second, _ = engine.submit("vision", 1, 1, 20)
    assert (second.status, second.started_at) == ("running", at(10))
    engine.run_to_end()
    job.refresh_from_db()
    assert (job.status, job.finished_at) == ("cancelled", at(10))


def test_cancel_finished_job_is_refused(make_engine):
    engine = make_engine()
    job, _ = engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    with pytest.raises(AlreadyFinished):
        engine.cancel(job.id)
    assert Job.objects.get().status == "succeeded"


def test_failed_outcome(make_engine):
    engine = make_engine()
    job, _ = engine.submit("vision", 1, 1, 20, actual_minutes=5, outcome="failed")
    engine.run_to_end()
    job.refresh_from_db()
    assert (job.status, job.finished_at) == ("failed", at(11))
    assert Job.objects.count() == 1
