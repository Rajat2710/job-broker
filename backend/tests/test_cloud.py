from datetime import datetime, timedelta, timezone

import pytest

from broker.cloud import CapacityUnavailable, FakeCloud, ScriptedCloud

T0 = datetime(2025, 3, 3, tzinfo=timezone.utc)


def test_same_seed_and_arguments_give_the_same_result():
    first = [FakeCloud(7, burst_rate=0).launch_node("gpu-s", T0, i) for i in range(50)]
    second = [FakeCloud(7, burst_rate=0).launch_node("gpu-s", T0, i) for i in range(50)]
    assert first == second
    assert {plan.ready_after_min for plan in first} <= {4, 5, 6, 7, 8, None}


def test_a_node_can_never_become_ready():
    cloud = FakeCloud(1, never_ready_rate=1, burst_rate=0)
    assert cloud.launch_node("gpu-s", T0, 0).ready_after_min is None


def test_about_three_percent_never_become_ready():
    cloud = FakeCloud(1, burst_rate=0)
    plans = [cloud.launch_node("gpu-s", T0, i) for i in range(2000)]
    share = sum(plan.ready_after_min is None for plan in plans) / 2000
    assert 0.02 <= share <= 0.04


def test_scripted_cloud_follows_its_list_then_says_ok():
    cloud = ScriptedCloud(["no_capacity", "never"])
    with pytest.raises(CapacityUnavailable):
        cloud.launch_node("gpu-s", T0, 0)
    assert cloud.launch_node("gpu-s", T0, 1).ready_after_min is None
    assert cloud.launch_node("gpu-s", T0, 2).ready_after_min == 6


def test_launch_is_refused_during_a_burst():
    with pytest.raises(CapacityUnavailable):
        FakeCloud(1, burst_rate=1).launch_node("gpu-s", T0, 0)


def test_bursts_are_the_same_for_the_whole_ten_minute_window():
    cloud = FakeCloud(1)
    windows = [cloud.in_burst(T0 + timedelta(minutes=10 * i)) for i in range(2000)]
    assert windows == [cloud.in_burst(T0 + timedelta(minutes=10 * i + 9)) for i in range(2000)]
    assert 0.02 <= sum(windows) / 2000 <= 0.10
