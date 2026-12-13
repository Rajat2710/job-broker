"""Queue order and node size. No database, no clock."""

from broker.billing import NODE_TYPES


def node_size(waiting_gpus: int, team_nodes: int) -> str:
    """P2: smallest type that holds the demand; gpu-l for big demand or a busy team."""
    if team_nodes >= 2 or waiting_gpus > 8:
        return "gpu-l"
    return next(name for name, (gpus, _) in NODE_TYPES.items() if gpus >= waiting_gpus)
