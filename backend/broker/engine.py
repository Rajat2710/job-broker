"""The clock, the events and the scheduler. Everything it knows is in the database."""

from contextlib import contextmanager
from datetime import datetime

from django.db import IntegrityError, transaction

from broker.models import Job, SimState


class Engine:
    def __init__(self, cloud):
        self.cloud = cloud

    @contextmanager
    def _locked(self):
        """One transaction that holds the clock row, so two requests cannot run at once."""
        with transaction.atomic():
            SimState.objects.get_or_create(pk=1)
            state = SimState.objects.select_for_update().get(pk=1)
            yield state
            state.save()

    def submit(
        self,
        team: str,
        gpus: int,
        priority: int,
        estimated_minutes: int,
        actual_minutes: int | None = None,
        outcome: str = "succeeded",
        client_key: str | None = None,
        at: datetime | None = None,
    ) -> tuple[Job, bool]:
        """Returns the job and whether it is new. `at` in the future makes it arrive then."""
        with self._locked() as state:
            try:
                with transaction.atomic():
                    job = Job.objects.create(
                        team=team,
                        gpus=gpus,
                        priority=priority,
                        estimated_minutes=estimated_minutes,
                        actual_minutes=actual_minutes or estimated_minutes,
                        outcome=outcome,
                        client_key=client_key,
                        submitted_at=at or state.now,
                    )
            except IntegrityError:
                if client_key is None:
                    raise
                # P8: the key is already used, so give back the first job.
                return Job.objects.get(team=team, client_key=client_key), False
        return job, True
