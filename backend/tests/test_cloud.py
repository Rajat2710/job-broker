from datetime import datetime, timezone

import pytest

from broker.cloud import CapacityUnavailable, FakeCloud, ScriptedCloud

T0 = datetime(2025, 3, 3, tzinfo=timezone.utc)


def test_same_seed_and_arguments_give_the_same_result():
    first = [FakeCloud(7, burst_rate=0).launch("gpu-s", T0, i) for i in range(50)]
    second = [FakeCloud(7, burst_rate=0).launch("gpu-s", T0, i) for i in range(50)]
    assert first == second
    assert {plan.ready_after_min for plan in first} <= {4, 5, 6, 7, 8, None}


def test_a_node_can_never_become_ready():
    cloud = FakeCloud(1, never_ready_rate=1, burst_rate=0)
    assert cloud.launch("gpu-s", T0, 0).ready_after_min is None


def test_about_three_percent_never_become_ready():
    cloud = FakeCloud(1, burst_rate=0)
    plans = [cloud.launch("gpu-s", T0, i) for i in range(2000)]
    share = sum(plan.ready_after_min is None for plan in plans) / 2000
    assert 0.02 <= share <= 0.04


def test_scripted_cloud_follows_its_list_then_says_ok():
    cloud = ScriptedCloud(["no_capacity", "never"])
    with pytest.raises(CapacityUnavailable):
        cloud.launch("gpu-s", T0, 0)
    assert cloud.launch("gpu-s", T0, 1).ready_after_min is None
    assert cloud.launch("gpu-s", T0, 2).ready_after_min == 6
