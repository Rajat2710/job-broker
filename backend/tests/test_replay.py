from io import StringIO

from django.core.management import call_command

from broker.reports import percentile, wait_stats
from broker.models import Job
from conftest import at


def test_percentile_is_nearest_rank():
    values = list(range(1, 11))
    assert [percentile(values, p) for p in (50, 90, 95, 100)] == [5, 9, 10, 10]


def test_wait_stats_per_team():
    def job(team, wait):
        return Job(team=team, submitted_at=at(0), started_at=None if wait is None else at(wait))

    stats = wait_stats([job("vision", 6), job("vision", 30), job("vision", None), job("nlp", 10)])
    assert stats == {
        "nlp": {"p50": 10, "p90": 10, "p95": 10, "max": 10, "within_10": 1.0},
        "vision": {"p50": 6, "p90": 30, "p95": 30, "max": 30, "within_10": 0.5},
    }


def test_replay_prints_each_team(db):
    out = StringIO()
    call_command("replay", "--policy", "fair", stdout=out)
    text = out.getvalue()
    assert "## fair" in text
    assert all(team in text for team in ["forecast", "nlp", "platform", "speech", "vision"])
    assert "Total cost" in text


def test_replay_compares_both_policies_on_the_same_jobs(db):
    out = StringIO()
    call_command("replay", "--policy", "fair", "--policy", "fcfs", stdout=out)
    fair, fcfs = out.getvalue().split("## fcfs")
    assert "Loaded 492 jobs" in fair and "Loaded 492 jobs" in fcfs
    assert Job.objects.exclude(started_at=None).count() == 492
