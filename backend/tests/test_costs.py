from datetime import timedelta
from decimal import Decimal

from broker.models import SimState
from broker.reports import costs
from conftest import T0, at


def report(start=T0, end=at(60)):
    rows = costs(start, end, SimState.objects.get().now)
    four = Decimal("0.0001")
    return {
        row["team"]: [str(row[k].quantize(four)) for k in ("gpu_hours", "cost", "busy_cost", "idle_cost")]
        for row in rows
    }


def test_one_job(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    assert report() == {"vision": ["0.3333", "0.5167", "0.3333", "0.1833"]}


def test_window_cuts_node_and_job(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    end = T0 + timedelta(minutes=15, seconds=30)
    assert report(end=end) == {"vision": ["0.1583", "0.2583", "0.1583", "0.1000"]}
    assert report(start=at(40)) == {}


def test_top_up_to_ten_minutes_is_idle(make_engine):
    engine = make_engine()
    SimState.objects.create(pk=1, idle_minutes=1)
    engine.submit("vision", 1, 1, 1)
    engine.run_to_end()
    assert report() == {"vision": ["0.0167", "0.1667", "0.0167", "0.1500"]}


def test_never_ready_node_goes_to_overhead(make_engine):
    engine = make_engine(["never"])
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    assert report()["overhead"] == ["0.0000", "0.2500", "0.0000", "0.2500"]


def test_running_node_is_counted_up_to_now(make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 60)
    engine.run_until(at(12))
    assert report() == {"vision": ["0.1000", "0.2000", "0.1000", "0.1000"]}


def test_cost_endpoint(client, make_engine):
    engine = make_engine()
    engine.submit("vision", 1, 1, 20)
    engine.run_to_end()
    rows = client.get("/api/costs").json()
    assert rows == [
        {"team": "vision", "gpu_hours": 0.3333, "cost": 0.5167, "busy_cost": 0.3333, "idle_cost": 0.1833}
    ]
    assert client.get("/api/costs?from=2025-03-03T00:40:00Z").json() == []
    assert client.get("/api/costs?from=yesterday").status_code == 400
