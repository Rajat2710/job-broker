"""A pretend cloud provider. It keeps no state: the same inputs give the same answer."""

import random
from datetime import datetime
from typing import NamedTuple


class CapacityUnavailable(Exception):
    pass


class LaunchPlan(NamedTuple):
    ready_after_min: int | None  # None: the node never becomes ready


class FakeCloud:
    def __init__(self, seed: int, boot=(4, 8), never_ready_rate=0.03, burst_rate=0.03):
        self.seed = seed
        self.boot = boot
        self.never_ready_rate = never_ready_rate
        self.burst_rate = burst_rate

    def in_burst(self, now: datetime) -> bool:
        window = int(now.timestamp()) // 600
        # A burst lasts up to 3 windows, so it can have started 2 windows ago.
        for start in (window - 2, window - 1, window):
            rng = random.Random(f"{self.seed}:burst:{start}")
            if rng.random() < self.burst_rate and start + rng.randint(1, 3) > window:
                return True
        return False

    def terminate_node(self, node_id: int) -> None:
        """Nothing to release: the fake keeps no state, and the engine records the stop."""

    def launch_node(self, node_type: str, now: datetime, attempt: int) -> LaunchPlan:
        if self.in_burst(now):
            raise CapacityUnavailable
        rng = random.Random(f"{self.seed}:launch:{attempt}")
        if rng.random() < self.never_ready_rate:
            return LaunchPlan(None)
        return LaunchPlan(rng.randint(*self.boot))


class ScriptedCloud:
    """For tests: attempt number i gets outcomes[i] ("ok", "no_capacity" or "never")."""

    def __init__(self, outcomes: list[str], boot_min=6):
        self.outcomes = outcomes
        self.boot_min = boot_min
        self.terminated = []  # node ids, so tests can check them

    def terminate_node(self, node_id: int) -> None:
        self.terminated.append(node_id)

    def launch_node(self, node_type: str, now: datetime, attempt: int) -> LaunchPlan:
        outcome = self.outcomes[attempt] if attempt < len(self.outcomes) else "ok"
        if outcome == "no_capacity":
            raise CapacityUnavailable
        return LaunchPlan(None if outcome == "never" else self.boot_min)
