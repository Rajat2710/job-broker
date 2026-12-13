"""HTTP endpoints. They check the input and call the engine; the rules are not here."""

from decimal import Decimal

from django.conf import settings
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from broker.billing import NODE_TYPES
from broker.cloud import FakeCloud
from broker.engine import ACTIVE, LIVE, AlreadyFinished, Engine
from broker.models import SIM_START, Event, Job, Node, SimState
from broker.reports import costs
from broker.trace import load_trace

PRIORITIES = ["low", "normal", "high"]  # the position is the number stored in the database


def get_engine() -> Engine:
    state, _ = SimState.objects.get_or_create(pk=1)
    return Engine(FakeCloud(seed=state.seed))


class NewJob(serializers.Serializer):
    team = serializers.CharField(max_length=50)
    gpus = serializers.ChoiceField(choices=[1, 2, 4, 8])
    estimated_minutes = serializers.IntegerField(min_value=1, max_value=10_000)
    priority = serializers.ChoiceField(choices=PRIORITIES, default="normal")
    # Simulation only: how long the job really runs. Empty means the estimate.
    actual_minutes = serializers.IntegerField(
        min_value=1, max_value=10_000, required=False, allow_null=True
    )
    client_key = serializers.CharField(max_length=100, required=False)

    def validate_team(self, team):
        if team == "overhead":  # D5: the cost report uses this name for failed launches
            raise serializers.ValidationError("This name is reserved.")
        return team


def job_data(job: Job) -> dict:
    return {
        "id": job.id,
        "team": job.team,
        "gpus": job.gpus,
        "priority": PRIORITIES[job.priority],
        "estimated_minutes": job.estimated_minutes,
        "status": job.status,
        "client_key": job.client_key,
        "node": job.node_id,
        "submitted_at": job.submitted_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


@api_view(["POST"])
def jobs(request):
    form = NewJob(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    priority = PRIORITIES.index(data.pop("priority"))
    job, created = get_engine().submit(priority=priority, **data)
    return Response(job_data(job), status=201 if created else 200)


@api_view(["GET"])
def job_detail(request, job_id):
    return Response(job_data(get_object_or_404(Job, pk=job_id)))


@api_view(["POST"])
def cancel(request, job_id):
    get_object_or_404(Job, pk=job_id)
    try:
        job = get_engine().cancel(job_id)
    except AlreadyFinished:
        return Response({"detail": "The job has already finished."}, status=409)
    return Response(job_data(job))


@api_view(["GET"])
def queue(request):
    # Jobs that are loaded to arrive later are not waiting yet.
    not_arrived = Event.objects.filter(kind="arrival", done=False).values("job_id")
    waiting = Job.objects.filter(status="queued").exclude(id__in=not_arrived)
    return Response([job_data(job) for job in waiting.order_by("submitted_at", "id")])


@api_view(["GET"])
def nodes(request):
    used = Sum("jobs__gpus", filter=Q(jobs__status__in=ACTIVE), default=0)
    live = Node.objects.filter(state__in=LIVE).annotate(used=used).order_by("id")
    return Response(
        [
            {
                "id": node.id,
                "node_type": node.node_type,
                "team": node.team,
                "state": node.state,
                "gpus": NODE_TYPES[node.node_type][0],
                "used_gpus": node.used,
                "launched_at": node.launched_at,
            }
            for node in live
        ]
    )


def sim_data() -> dict:
    state, _ = SimState.objects.get_or_create(pk=1)
    return {
        "now": state.now,
        "policy": state.policy,
        "idle_minutes": state.idle_minutes,
        "max_nodes": state.max_nodes,
    }


@api_view(["GET"])
def sim(request):
    return Response(sim_data())


class Advance(serializers.Serializer):
    minutes = serializers.IntegerField(min_value=1, max_value=20_000)


@api_view(["POST"])
def advance(request):
    form = Advance(data=request.data)
    form.is_valid(raise_exception=True)
    get_engine().advance(form.validated_data["minutes"])
    return Response(sim_data())


@api_view(["POST"])
def run(request):
    get_engine().run_to_end()
    return Response(sim_data())


@api_view(["POST"])
def load(request):
    loaded, rejected = load_trace(settings.TRACE_PATH, get_engine())
    return Response({"loaded": loaded, "rejected": rejected})


@api_view(["POST"])
def reset(request):
    get_engine().reset()
    return Response(sim_data())


@api_view(["GET"])
def cost_report(request):
    """?from=&to= default to the whole simulation so far."""
    state, _ = SimState.objects.get_or_create(pk=1)
    time_field = serializers.DateTimeField()  # a bad time raises a 400

    def param(name, default):
        value = request.query_params.get(name)
        return default if value is None else time_field.run_validation(value)

    rows = costs(param("from", SIM_START), param("to", state.now), state.now)
    four = Decimal("0.0001")
    return Response(
        [{k: v if k == "team" else v.quantize(four) for k, v in row.items()} for row in rows]
    )
