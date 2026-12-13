from datetime import datetime, timedelta, timezone

import pytest

from broker.cloud import ScriptedCloud
from broker.engine import Engine

T0 = datetime(2025, 3, 3, tzinfo=timezone.utc)


def at(minutes):
    return T0 + timedelta(minutes=minutes)


@pytest.fixture
def make_engine(db):
    def make(outcomes=()):
        return Engine(ScriptedCloud(list(outcomes)))

    return make
