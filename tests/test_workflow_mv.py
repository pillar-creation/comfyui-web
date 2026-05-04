from app.services.workflow_mv import build_mv_workflow


def test_build_mv_workflow_updates_fields():
    template = {
        "40": {"inputs": {"image": "old.png"}},
        "67": {"inputs": {"steps": 10, "seed": 1}},
    }

    payload = build_mv_workflow(
        template,
        input_node_id="40",
        sampler_node_id="67",
        image_filename="new.png",
        steps=30,
        seed=123,
    )

    assert payload["40"]["inputs"]["image"] == "new.png"
    assert payload["67"]["inputs"]["steps"] == 30
    assert payload["67"]["inputs"]["seed"] == 123
    assert template["40"]["inputs"]["image"] == "old.png"
