from datetime import datetime, timedelta, timezone
from decimal import Decimal

from broker.billing import billed_seconds, node_cost

T0 = datetime(2025, 3, 3, tzinfo=timezone.utc)


def test_short_life_is_billed_as_ten_minutes():
    assert billed_seconds(T0, T0 + timedelta(minutes=3)) == 600


def test_long_life_is_billed_per_second():
    assert billed_seconds(T0, T0 + timedelta(minutes=31)) == 1860


def test_one_hour_of_gpu_m_costs_its_hourly_price():
    assert node_cost("gpu-m", 3600) == Decimal("4.50")
