import pytest

from broker import policy


@pytest.mark.parametrize(
    "waiting_gpus, team_nodes, expected",
    [(1, 0, "gpu-s"), (2, 0, "gpu-m"), (8, 0, "gpu-l"), (1, 2, "gpu-l"), (9, 0, "gpu-l")],
)
def test_node_size(waiting_gpus, team_nodes, expected):
    assert policy.node_size(waiting_gpus, team_nodes) == expected
