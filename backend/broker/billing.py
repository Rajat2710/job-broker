"""Node types and cost maths. No database, no clock."""

from datetime import datetime
from decimal import Decimal

# name: (GPUs, price per hour)
NODE_TYPES = {
    "gpu-s": (1, Decimal("1.00")),
    "gpu-m": (4, Decimal("4.50")),
    "gpu-l": (8, Decimal("8.50")),
}
MINIMUM_SECONDS = 600  # every node is billed for at least 10 minutes


def billed_seconds(launched_at: datetime, end_at: datetime) -> int:
    return max(int((end_at - launched_at).total_seconds()), MINIMUM_SECONDS)


def node_cost(node_type: str, seconds: int) -> Decimal:
    price_per_hour = NODE_TYPES[node_type][1]
    return price_per_hour * seconds / 3600
