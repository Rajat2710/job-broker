from datetime import datetime, timezone

import pytest
from django.db import IntegrityError

from broker.models import Job, SimState

T0 = datetime(2025, 3, 3, tzinfo=timezone.utc)


def make_job(team, client_key):
    return Job.objects.create(
        team=team,
        client_key=client_key,
        gpus=1,
        estimated_minutes=10,
        actual_minutes=10,
        submitted_at=T0,
    )


@pytest.mark.django_db
def test_same_client_key_twice_for_one_team_is_refused():
    make_job("vision", "k1")
    with pytest.raises(IntegrityError):
        make_job("vision", "k1")


@pytest.mark.django_db
def test_other_team_or_no_key_is_allowed():
    make_job("vision", "k1")
    make_job("speech", "k1")
    make_job("vision", None)
    make_job("vision", None)
    assert Job.objects.count() == 4


@pytest.mark.django_db
def test_new_simulation_starts_at_fixed_time_with_default_limits():
    state = SimState.objects.create()
    state.refresh_from_db()
    assert (state.now, state.idle_minutes, state.max_nodes, state.launch_attempts) == (T0, 5, 10, 0)
