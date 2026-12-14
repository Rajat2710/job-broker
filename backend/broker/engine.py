"""The clock, the events and the scheduler. Everything it knows is in the database."""

from contextlib import contextmanager
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum

from broker import policy
from broker.billing import MINIMUM_SECONDS, NODE_TYPES
from broker.cloud import CapacityUnavailable
from broker.models import Event, Job, Node, SimState

ACTIVE = ["queued", "running"]  # job states that hold GPUs on a node
LIVE = ["starting", "ready"]
# P10: order of events that happen at the same instant.
FINISH_OR_READY, TIMER, ARRIVAL = 0, 1, 2
NEVER_READY_MINUTES = 15


class AlreadyFinished(Exception):
    pass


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

    def cancel(self, job_id: int) -> Job:
        with self._locked() as state:
            job = Job.objects.get(pk=job_id)
            if job.status not in ACTIVE:
                raise AlreadyFinished
            job.status = "cancelled"
            job.finished_at = state.now
            job.save()
            if job.node:
                self._mark_if_idle(state, job.node)
            self._schedule(state)
        return job

    def reset(self) -> None:
        """Delete everything; the next request starts a new simulation."""
        with transaction.atomic():
            for model in (Event, Job, Node, SimState):
                model.objects.all().delete()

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
            elif event.kind == "never_ready":
                self._drop(state, event.node)
            elif event.kind == "idle_check":
                self._idle_check(state, event.node)
            # "arrival" and "retry" events only have to wake the scheduler.
            event.done = True
            event.save()
            self._schedule(state)
        return True

    def _schedule(self, state: SimState) -> None:
        not_arrived = Event.objects.filter(kind="arrival", done=False).values("job_id")
        waiting = Job.objects.filter(status="queued", node=None).exclude(id__in=not_arrived)
        waiting = list(waiting)
        # P5: set when a starved job cannot be placed.
        no_new_nodes = False
        held_teams = set()
        # Remembered so a long queue does not ask the database the same thing for every job.
        placed = Job.objects.filter(status__in=ACTIVE, node__isnull=False)
        usage = dict(placed.values_list("team").annotate(Sum("gpus")))
        full = False  # at the node limit with no idle node to stop
        no_room = {}  # team -> smallest job size that fits on none of its nodes
        while waiting:
            job = policy.next_job(waiting, usage, state.now, state.policy)
            waiting.remove(job)
            if job.team in held_teams:
                continue
            node = None
            if job.gpus < no_room.get(job.team, 9):  # 9: more than any node has
                node = self._node_with_room(job)
                if node is None:
                    no_room[job.team] = job.gpus
            if node is None and not no_new_nodes and not full:
                demand = job.gpus + sum(other.gpus for other in waiting if other.team == job.team)
                node = self._launch(state, job.team, demand)
                if node:
                    no_room.pop(job.team, None)
                else:
                    full = self._is_full(state)
            if node:
                self._place(state, job, node)
                usage[job.team] = usage.get(job.team, 0) + job.gpus
            elif state.policy == "fair" and policy.is_starved(job, state.now):
                no_new_nodes = True
                held_teams.add(job.team)

    def _node_with_room(self, job: Job) -> Node | None:
        """D1, P1: only the team's own nodes. P12 decides between several."""
        used = Sum("jobs__gpus", filter=Q(jobs__status__in=ACTIVE), default=0)
        nodes = Node.objects.filter(team=job.team, state__in=LIVE).annotate(used=used)

        def free(node):
            return NODE_TYPES[node.node_type][0] - node.used

        return min(
            (node for node in nodes if free(node) >= job.gpus),
            key=lambda node: (node.state != "ready", free(node), node.id),
            default=None,
        )

    def _is_full(self, state: SimState) -> bool:
        live = Node.objects.filter(state__in=LIVE)
        idle = Node.objects.filter(state="ready", idle_since__isnull=False)
        return live.count() >= state.max_nodes and not idle.exists()

    def _launch(self, state: SimState, team: str, demand: int) -> Node | None:
        live = Node.objects.filter(state__in=LIVE)
        node_type = policy.node_size(demand, live.filter(team=team).count())
        block = state.blocked.get(node_type)
        if block and state.now < datetime.fromisoformat(block["retry_at"]):
            return None
        if live.count() >= state.max_nodes:
            # P6: make room by stopping the node idle longest, of any team, even a young one.
            idle = Node.objects.filter(state="ready", idle_since__isnull=False)
            oldest = idle.order_by("idle_since", "id").first()
            if oldest is None:
                return None
            self._terminate(state, oldest)
        attempt = state.launch_attempts
        state.launch_attempts += 1
        try:
            plan = self.cloud.launch_node(node_type, state.now, attempt)
        except CapacityUnavailable:
            self._block(state, node_type)
            return None
        state.blocked.pop(node_type, None)
        node = Node.objects.create(
            node_type=node_type, team=team, state="starting", launched_at=state.now
        )
        if plan.ready_after_min is None:
            node.never_ready = True
            node.save()
            drop_at = state.now + timedelta(minutes=NEVER_READY_MINUTES)
            Event.objects.create(at=drop_at, rank=TIMER, kind="never_ready", node=node)
        else:
            ready_at = state.now + timedelta(minutes=plan.ready_after_min)
            Event.objects.create(at=ready_at, rank=FINISH_OR_READY, kind="ready", node=node)
        return node

    def _block(self, state: SimState, node_type: str) -> None:
        """P3: retry after 1, 2, 4, then every 8 minutes."""
        refusals = state.blocked.get(node_type, {}).get("refusals", 0) + 1
        retry_at = state.now + timedelta(minutes=min(2 ** (refusals - 1), 8))
        state.blocked[node_type] = {"retry_at": retry_at.isoformat(), "refusals": refusals}
        Event.objects.create(at=retry_at, rank=TIMER, kind="retry")

    def _drop(self, state: SimState, node: Node) -> None:
        """P4: give up on the node; its jobs wait for another one."""
        node.jobs.filter(status="queued").update(node=None)
        self._terminate(state, node)

    def _place(self, state: SimState, job: Job, node: Node) -> None:
        job.node = node
        job.save()
        node.idle_since = None
        node.save()
        if node.state == "ready":
            self._start(state, job)

    def _node_ready(self, state: SimState, node: Node) -> None:
        node.state = "ready"
        node.ready_at = state.now
        node.save()
        for job in node.jobs.filter(status="queued"):
            self._start(state, job)
        self._mark_if_idle(state, node)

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
        self._mark_if_idle(state, job.node)

    def _mark_if_idle(self, state: SimState, node: Node) -> None:
        if node.state != "ready" or node.jobs.filter(status__in=ACTIVE).exists():
            return
        node.idle_since = state.now
        node.save()
        check_at = self._stop_time(state, node)
        Event.objects.create(at=check_at, rank=TIMER, kind="idle_check", node=node)

    def _stop_time(self, state: SimState, node: Node) -> datetime:
        """D4, P7: idle long enough, and not younger than the 10 minutes already billed."""
        return max(
            node.idle_since + timedelta(minutes=state.idle_minutes),
            node.launched_at + timedelta(seconds=MINIMUM_SECONDS),
        )

    def _idle_check(self, state: SimState, node: Node) -> None:
        # The node may have been used or stopped since this check was planned.
        if node.state == "ready" and node.idle_since and state.now >= self._stop_time(state, node):
            self._terminate(state, node)

    def _terminate(self, state: SimState, node: Node) -> None:
        node.state = "terminated"
        node.terminated_at = state.now
        node.save()
        self.cloud.terminate_node(node.id)
