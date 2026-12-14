from broker.models import Job, Node, SimState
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


def test_new_node_is_sized_for_all_the_team_s_waiting_gpus(make_engine):
    engine = make_engine()
    SimState.objects.create(pk=1, max_nodes=0)  # hold every job back
    for _ in range(3):
        engine.submit("vision", 1, 1, 20)
    SimState.objects.update(max_nodes=10)
    engine.schedule()
    assert [node.node_type for node in Node.objects.all()] == ["gpu-m"]


def test_idle_node_is_stopped_after_five_minutes(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    node = Node.objects.get()
    assert (node.state, node.terminated_at) == ("terminated", at(31))


def test_ten_minute_minimum(make_engine):
    engine = make_engine()
    SimState.objects.create(pk=1, idle_minutes=1)
    engine.submit("vision", 1, 1, 1)
    engine.run_to_end()
    assert Node.objects.get().terminated_at == at(10)


def test_an_old_idle_check_does_not_stop_a_node_that_was_used_again(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_until(at(28))
    engine.submit("vision", 1, 1, 1)
    engine.run_to_end()
    assert Node.objects.get().terminated_at == at(34)


def test_idle_minutes_come_from_the_setting_and_survive_a_reset(make_engine, settings):
    settings.IDLE_MINUTES = 2
    engine = make_engine()
    for _ in range(2):
        engine.submit("vision", 1, 1, 20)
        engine.run_to_end()
        assert Node.objects.get().terminated_at == at(28)
        engine.reset()


def test_the_provider_is_told_to_terminate_a_stopped_node(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    assert engine.cloud.terminated == [Node.objects.get().id]
