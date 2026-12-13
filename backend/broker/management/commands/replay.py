"""Replay the trace and print waits and costs. This deletes the current simulation."""

from django.conf import settings
from django.core.management.base import BaseCommand

from broker.cloud import FakeCloud
from broker.engine import Engine
from broker.models import SIM_START, Job, SimState
from broker.reports import costs, wait_stats
from broker.trace import load_trace


class Command(BaseCommand):
    help = "Replay the trace under one or more queue policies (deletes the current simulation)."

    def add_arguments(self, parser):
        parser.add_argument("--policy", action="append", choices=["fair", "fcfs"])

    def handle(self, *args, **options):
        for policy in options["policy"] or ["fair"]:
            self.replay(policy)

    def replay(self, policy: str):
        engine = Engine(FakeCloud(seed=SimState._meta.get_field("seed").default))
        loaded, rejected = load_trace(settings.TRACE_PATH, engine)
        SimState.objects.update(policy=policy)
        engine.run_to_end()

        now = SimState.objects.get().now
        waits = wait_stats(Job.objects.all())
        money = {row["team"]: row for row in costs(SIM_START, now, now)}

        self.stdout.write(f"## {policy}\n")
        self.stdout.write(f"Loaded {loaded} jobs, rejected {len(rejected)}: {'; '.join(rejected)}.")
        self.stdout.write(f"The last event is at {now:%Y-%m-%d %H:%M} UTC.\n")
        self.stdout.write(
            "| team | p50 | p90 | p95 | max | started within 10 min "
            "| GPU-hours | cost | idle cost |\n|---|---|---|---|---|---|---|---|---|"
        )
        for team in sorted(waits.keys() | money.keys()):
            wait = waits.get(team)  # "overhead" has a cost but no jobs
            cells = (
                [f"{wait[k]:.0f}" for k in ("p50", "p90", "p95", "max")]
                + [f"{wait['within_10']:.0%}"]
                if wait
                else ["-"] * 5
            )
            row = money[team]
            cells += [f"{row[k]:.2f}" for k in ("gpu_hours", "cost", "idle_cost")]
            self.stdout.write(f"| {team} | " + " | ".join(cells) + " |")
        total = sum(row["cost"] for row in money.values())
        idle = sum(row["idle_cost"] for row in money.values())
        self.stdout.write(f"\nTotal cost: {total:.2f} (idle {idle:.2f}). Waits are in minutes.\n")
