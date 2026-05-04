from app.services.comfy_progress import progress_from_nodes


def test_progress_from_nodes_picks_highest_ratio():
    nodes = {
        "a": {"value": 1, "max": 4, "display_node_id": "86"},
        "b": {"value": 9, "max": 10, "display_node_id": "85"},
    }
    pct, msg = progress_from_nodes(nodes)
    assert pct == 90
    assert "85" in msg
    assert "9/10" in msg
