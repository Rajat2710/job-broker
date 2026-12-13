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
