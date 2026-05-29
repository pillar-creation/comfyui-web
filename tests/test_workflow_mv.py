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


def test_build_mv_workflow_keeps_steps_for_sampler_advanced_split():
    """Wan-style dual sampler: do not replace template steps (e.g. 4) with form steps (24)."""
    template = {
        "120": {"inputs": {"image": "old.jpg"}},
        "86": {
            "class_type": "KSamplerAdvanced",
            "inputs": {
                "steps": 4,
                "noise_seed": 1,
                "start_at_step": 0,
                "end_at_step": 2,
            },
        },
        "85": {
            "class_type": "KSamplerAdvanced",
            "inputs": {
                "steps": 4,
                "noise_seed": 2,
                "start_at_step": 2,
                "end_at_step": 4,
            },
        },
    }
    payload = build_mv_workflow(
        template,
        input_node_id="120",
        sampler_node_id="86",
        image_filename="web.jpg",
        steps=24,
        seed=0,
    )
    assert payload["86"]["inputs"]["steps"] == 4
    assert payload["85"]["inputs"]["steps"] == 4
    assert payload["86"]["inputs"]["noise_seed"] == 0
    assert payload["85"]["inputs"]["noise_seed"] == 0
