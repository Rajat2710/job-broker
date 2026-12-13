from datetime import datetime, timedelta

import pytest

from broker.models import Job

pytestmark = pytest.mark.django_db

JOB = {"team": "vision", "gpus": 1, "estimated_minutes": 20}


def post(client, url, body=None):
    return client.post(url, body or {}, content_type="application/json")


def test_submit_and_read_a_job(client):
    created = post(client, "/api/jobs", {**JOB, "priority": "high"})
    assert created.status_code == 201
    job = client.get(f"/api/jobs/{created.json()['id']}").json()
    assert (job["team"], job["priority"], job["status"]) == ("vision", "high", "queued")
    assert client.get("/api/jobs/999999").status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"gpus": 3},
        {"estimated_minutes": 0},
        {"estimated_minutes": -5},
        {"priority": "urgent"},
        {"team": ""},
        {"team": "overhead"},
    ],
)
def test_bad_input_is_refused_and_creates_nothing(client, change):
    assert post(client, "/api/jobs", {**JOB, **change}).status_code == 400
    assert not Job.objects.exists()


def test_duplicate_key_returns_the_same_job(client):
    first = post(client, "/api/jobs", {**JOB, "client_key": "k1"})
    second = post(client, "/api/jobs", {**JOB, "client_key": "k1"})
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert Job.objects.count() == 1


def test_cancel(client):
    job_id = post(client, "/api/jobs", JOB).json()["id"]
    cancelled = post(client, f"/api/jobs/{job_id}/cancel")
    assert (cancelled.status_code, cancelled.json()["status"]) == (200, "cancelled")
    assert post(client, f"/api/jobs/{job_id}/cancel").status_code == 409
    assert post(client, "/api/jobs/999999/cancel").status_code == 404


def test_queue_nodes_and_clock(client):
    post(client, "/api/jobs", JOB)
    assert [job["team"] for job in client.get("/api/queue").json()] == ["vision"]
    node = client.get("/api/nodes").json()[0]
    assert (node["team"], node["state"], node["used_gpus"]) == ("vision", "starting", 1)
    assert client.get("/api/sim").json()["now"] == "2025-03-03T00:00:00Z"
    moved = post(client, "/api/sim/advance", {"minutes": 10})
    assert (moved.status_code, moved.json()["now"]) == (200, "2025-03-03T00:10:00Z")
    assert client.get("/api/queue").json() == []
    assert post(client, "/api/sim/run").status_code == 200
    assert client.get("/api/nodes").json() == []


@pytest.mark.parametrize("minutes", [-1, 0, 20_001, "soon", None])
def test_bad_advance_is_refused(client, minutes):
    assert post(client, "/api/sim/advance", {"minutes": minutes}).status_code == 400
    assert client.get("/api/sim").json()["now"] == "2025-03-03T00:00:00Z"


def test_reset(client):
    post(client, "/api/jobs", JOB)
    post(client, "/api/sim/advance", {"minutes": 10})
    assert post(client, "/api/sim/reset").status_code == 200
    assert not Job.objects.exists()
    assert client.get("/api/sim").json()["now"] == "2025-03-03T00:00:00Z"


def test_actual_minutes_can_differ_from_the_estimate(client):
    job_id = post(client, "/api/jobs", {**JOB, "estimated_minutes": 30, "actual_minutes": 10}).json()["id"]
    post(client, "/api/sim/run")
    job = client.get(f"/api/jobs/{job_id}").json()
    started, finished = (datetime.fromisoformat(job[k]) for k in ("started_at", "finished_at"))
    assert (finished - started, job["estimated_minutes"]) == (timedelta(minutes=10), 30)


def test_empty_actual_minutes_means_the_estimate_and_zero_is_refused(client):
    assert post(client, "/api/jobs", {**JOB, "actual_minutes": 0}).status_code == 400
    assert post(client, "/api/jobs", {**JOB, "actual_minutes": None}).status_code == 201
    assert Job.objects.get().actual_minutes == 20
