from broker.models import Job, Node
from conftest import T0, at


def test_duplicate_key(make_engine):
    engine = make_engine()
    first, created = engine.submit("vision", 1, 1, 20, client_key="k1")
    second, created_again = engine.submit("vision", 1, 1, 20, client_key="k1")
    assert (created, created_again) == (True, False)
    assert second.id == first.id
    assert Job.objects.count() == 1


def test_one_job(make_engine):
    engine = make_engine()
    job, _ = engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    job.refresh_from_db()
    assert (job.status, job.started_at, job.finished_at) == ("succeeded", at(6), at(26))


def test_job_submitted_for_later_waits_for_its_arrival(make_engine):
    engine = make_engine()
    job, _ = engine.submit("vision", 1, 1, 20, at=at(10))
    engine.run_until(at(5))
    assert not Node.objects.exists()
    engine.run_to_end()
    job.refresh_from_db()
    assert (job.submitted_at, job.started_at) == (at(10), at(16))


def test_same_team_shares(make_engine):
    engine = make_engine()
    first, _ = engine.submit("speech", 2, 1, 20)
    engine.run_until(at(1))
    second, _ = engine.submit("speech", 2, 1, 20)
    engine.run_to_end()
    first.refresh_from_db()
    second.refresh_from_db()
    assert [node.node_type for node in Node.objects.all()] == ["gpu-m"]
    assert first.started_at == second.started_at == at(6)


def test_other_team_gets_own_node(make_engine):
    engine = make_engine()
    engine.submit("speech", 2, 1, 20)
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    assert sorted(node.team for node in Node.objects.all()) == ["speech", "vision"]


def test_reuses_idle_node(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_until(at(28))
    second, _ = engine.submit("vision", 1, 1, 20)
    assert (second.status, second.started_at) == ("running", at(28))
    assert Node.objects.count() == 1
