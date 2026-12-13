"""The clock, the events and the scheduler. Everything it knows is in the database."""

from contextlib import contextmanager
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction

from broker.billing import NODE_TYPES
from broker.cloud import CapacityUnavailable
from broker.models import Event, Job, Node, SimState

# P10: order of events that happen at the same instant.
FINISH_OR_READY, TIMER, ARRIVAL = 0, 1, 2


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
            if job.submitted_at > state.now:
                Event.objects.create(at=job.submitted_at, rank=ARRIVAL, kind="arrival", job=job)
            self._schedule(state)
        job.refresh_from_db()
        return job, True

    def schedule(self) -> None:
        with self._locked() as state:
            self._schedule(state)

    def run_until(self, t: datetime) -> None:
        while self._step(t):
            pass
        with self._locked() as state:
            state.now = max(state.now, t)

    def advance(self, minutes: int) -> None:
        with self._locked() as state:
            target = state.now + timedelta(minutes=minutes)
        self.run_until(target)

    def run_to_end(self) -> None:
        while self._step(None):
            pass

    def _step(self, until: datetime | None) -> bool:
        """Handle the earliest pending event. False when there is none up to `until`."""
        with self._locked() as state:
            events = Event.objects.filter(done=False)
            if until is not None:
                events = events.filter(at__lte=until)
            event = events.order_by("at", "rank", "id").first()
            if event is None:
                return False
            state.now = event.at
            if event.kind == "ready":
                self._node_ready(state, event.node)
            elif event.kind == "finish":
                self._finish(state, event.job)
            # An "arrival" event only has to wake the scheduler.
            event.done = True
            event.save()
            self._schedule(state)
        return True

    def _schedule(self, state: SimState) -> None:
        not_arrived = Event.objects.filter(kind="arrival", done=False).values("job_id")
        waiting = Job.objects.filter(status="queued", node=None).exclude(id__in=not_arrived)
        for job in waiting.order_by("submitted_at", "id"):
            node = self._launch(state, job.team, job.gpus)
            if node:
                self._place(state, job, node)

    def _launch(self, state: SimState, team: str, demand: int) -> Node | None:
        node_type = next(name for name, (gpus, _) in NODE_TYPES.items() if gpus >= demand)
        attempt = state.launch_attempts
        state.launch_attempts += 1
        try:
            plan = self.cloud.launch(node_type, state.now, attempt)
        except CapacityUnavailable:
            return None
        node = Node.objects.create(
            node_type=node_type, team=team, state="starting", launched_at=state.now
        )
        ready_at = state.now + timedelta(minutes=plan.ready_after_min)
        Event.objects.create(at=ready_at, rank=FINISH_OR_READY, kind="ready", node=node)
        return node

    def _place(self, state: SimState, job: Job, node: Node) -> None:
        job.node = node
        job.save()
        if node.state == "ready":
            self._start(state, job)

    def _node_ready(self, state: SimState, node: Node) -> None:
        node.state = "ready"
        node.ready_at = state.now
        node.save()
        for job in node.jobs.filter(status="queued"):
            self._start(state, job)

    def _start(self, state: SimState, job: Job) -> None:
        job.status = "running"
        job.started_at = state.now
        job.save()
        done_at = state.now + timedelta(minutes=job.actual_minutes)
        Event.objects.create(at=done_at, rank=FINISH_OR_READY, kind="finish", job=job)

    def _finish(self, state: SimState, job: Job) -> None:
        if job.status != "running":
            return
        job.status = job.outcome
        job.finished_at = state.now
        job.save()
