from datetime import datetime, timezone

from django.conf import settings
from django.db import models

SIM_START = datetime(2025, 3, 3, tzinfo=timezone.utc)


def choices(*values):
    return [(value, value) for value in values]


def default_idle_minutes() -> int:
    return settings.IDLE_MINUTES


class Node(models.Model):
    node_type = models.CharField(max_length=10)
    team = models.CharField(max_length=50)
    state = models.CharField(max_length=10, choices=choices("starting", "ready", "terminated"))
    launched_at = models.DateTimeField()
    ready_at = models.DateTimeField(null=True)
    idle_since = models.DateTimeField(null=True)
    terminated_at = models.DateTimeField(null=True)
    never_ready = models.BooleanField(default=False)


class Job(models.Model):
    client_key = models.CharField(max_length=100, null=True)
    team = models.CharField(max_length=50)
    gpus = models.PositiveIntegerField(choices=[(1, 1), (2, 2), (4, 4), (8, 8)])
    priority = models.IntegerField(choices=[(0, "low"), (1, "normal"), (2, "high")], default=1)
    estimated_minutes = models.PositiveIntegerField()
    actual_minutes = models.PositiveIntegerField()
    outcome = models.CharField(
        max_length=10, choices=choices("succeeded", "failed", "cancelled"), default="succeeded"
    )
    status = models.CharField(
        max_length=10,
        choices=choices("queued", "running", "succeeded", "failed", "cancelled"),
        default="queued",
    )
    node = models.ForeignKey(Node, null=True, on_delete=models.PROTECT, related_name="jobs")
    submitted_at = models.DateTimeField()
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            # P8: a client key is unique per team.
            models.UniqueConstraint(
                fields=["team", "client_key"],
                condition=models.Q(client_key__isnull=False),
                name="unique_client_key_per_team",
            )
        ]


class Event(models.Model):
    at = models.DateTimeField()
    rank = models.PositiveSmallIntegerField()  # P10: 0 finish/ready, 1 timer, 2 arrival
    kind = models.CharField(max_length=20)
    job = models.ForeignKey(Job, null=True, on_delete=models.CASCADE)
    node = models.ForeignKey(Node, null=True, on_delete=models.CASCADE)
    done = models.BooleanField(default=False)


class SimState(models.Model):
    """One row only: the clock and the settings."""

    now = models.DateTimeField(default=SIM_START)
    seed = models.IntegerField(default=1)
    policy = models.CharField(max_length=10, choices=choices("fair", "fcfs"), default="fair")
    idle_minutes = models.PositiveIntegerField(default=default_idle_minutes)
    max_nodes = models.PositiveIntegerField(default=10)
    launch_attempts = models.PositiveIntegerField(default=0)
    # P3: node type -> {"retry_at": ISO time, "refusals": count}
    blocked = models.JSONField(default=dict)
