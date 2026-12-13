from django.conf import settings

from broker.models import Job
from broker.trace import load_trace
from conftest import at


def test_real_file_loads_and_rejects_two_rows(make_engine):
    loaded, rejected = load_trace(settings.TRACE_PATH, make_engine())
    assert loaded == 492
    assert [reason.split(": ")[1] for reason in rejected] == ["gpus=3 (team nlp)", "gpus=16 (team nlp)"]


def test_loading_twice_does_not_double_the_jobs(make_engine):
    engine = make_engine()
    load_trace(settings.TRACE_PATH, engine)
    load_trace(settings.TRACE_PATH, engine)
    assert Job.objects.count() == 492


def test_times_are_converted_to_utc(make_engine, tmp_path):
    path = tmp_path / "trace.csv"
    path.write_text(
        "submitted_at,team,gpus,estimated_minutes,actual_minutes,priority,outcome\n"
        "2025-03-03T01:10:00+01:00,vision,1,30,20,high,cancelled\n"
    )
    engine = make_engine()
    load_trace(path, engine)
    job = Job.objects.get()
    assert (job.submitted_at, job.priority, job.status) == (at(10), 2, "queued")
    engine.run_to_end()
    job.refresh_from_db()
    assert (job.status, job.started_at, job.finished_at) == ("cancelled", at(16), at(36))


def test_load_trace_endpoint(client, db):
    response = client.post("/api/sim/load-trace")
    assert response.status_code == 200
    assert (response.json()["loaded"], len(response.json()["rejected"])) == (492, 2)
    assert client.get("/api/queue").json() == []  # nothing has arrived yet
