from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any


class WorkflowTemplateError(RuntimeError):
    pass


UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _extract_widget_value(node: dict[str, Any], input_name: str, widget_name: str, widget_idx: int) -> Any:
    widgets_values = node.get("widgets_values", [])
    if isinstance(widgets_values, dict):
        return widgets_values.get(widget_name)
    if isinstance(widgets_values, list):
        # KSamplerAdvanced has an extra "control_after_generate" widget in list payload
        # that is not listed in node inputs and would otherwise shift index mapping.
        if node.get("type") == "KSamplerAdvanced":
            sampler_map = {
                "add_noise": 0,
                "noise_seed": 1,
                "steps": 3,
                "cfg": 4,
                "sampler_name": 5,
                "scheduler": 6,
                "start_at_step": 7,
                "end_at_step": 8,
                "return_with_leftover_noise": 9,
            }
            mapped_idx = sampler_map.get(input_name)
            if mapped_idx is not None and mapped_idx < len(widgets_values):
                return widgets_values[mapped_idx]
    if isinstance(widgets_values, list) and widget_idx < len(widgets_values):
        return widgets_values[widget_idx]
    return None


def _graph_to_prompt(workflow: dict[str, Any]) -> dict[str, Any]:
    nodes = workflow.get("nodes", [])
    links = workflow.get("links", [])
    definitions = workflow.get("definitions", {})
    subgraphs = definitions.get("subgraphs", [])

    if not nodes:
        raise WorkflowTemplateError("Workflow graph has no nodes.")

    top_load = next((n for n in nodes if n.get("type") == "LoadImage"), None)
    top_save = next((n for n in nodes if n.get("type") == "SaveVideo"), None)
    top_subgraph_node = next(
        (
            n
            for n in nodes
            if isinstance(n.get("type"), str)
            and UUID_RE.match(n["type"] or "")
            and any(o.get("type") == "VIDEO" for o in n.get("outputs", []))
        ),
        None,
    )
    if not top_load or not top_save or not top_subgraph_node:
        raise WorkflowTemplateError("Workflow must include LoadImage, SaveVideo and mv subgraph nodes.")

    subgraph_id = top_subgraph_node["type"]
    subgraph = next((sg for sg in subgraphs if sg.get("id") == subgraph_id), None)
    if not subgraph:
        raise WorkflowTemplateError("Subgraph definition for mv workflow not found.")

    sub_nodes = [
        n
        for n in subgraph.get("nodes", [])
        if n.get("type") not in {"Note", "MarkdownNote"}
    ]
    sub_links = subgraph.get("links", [])
    link_map = {}
    for link in sub_links:
        if isinstance(link, dict):
            link_map[link["id"]] = (link["origin_id"], link["origin_slot"])
        else:
            link_map[link[0]] = (link[1], link[2])

    prompt: dict[str, Any] = {}
    for node in sub_nodes:
        node_id = str(node["id"])
        node_inputs: dict[str, Any] = {}
        widget_idx = 0
        for input_def in node.get("inputs", []):
            name = input_def.get("name")
            if not name:
                continue

            link_id = input_def.get("link")
            if link_id:
                origin_id, origin_slot = link_map.get(link_id, (None, None))
                if origin_id is not None and origin_id != -10:
                    node_inputs[name] = [str(origin_id), origin_slot]
                    continue

            widget = input_def.get("widget")
            if isinstance(widget, dict) and widget.get("name"):
                value = _extract_widget_value(node, name, widget["name"], widget_idx)
                if value is not None:
                    node_inputs[name] = value
                widget_idx += 1

        prompt[node_id] = {
            "class_type": node["type"],
            "inputs": node_inputs,
        }

    load_id = str(top_load["id"])
    prompt[load_id] = {
        "class_type": "LoadImage",
        "inputs": {"image": "example.png", "upload": "image"},
    }

    wan_node_id = next(
        (str(n["id"]) for n in sub_nodes if n.get("type") == "WanImageToVideo"),
        None,
    )
    create_video_id = next(
        (str(n["id"]) for n in sub_nodes if n.get("type") == "CreateVideo"),
        None,
    )
    if not wan_node_id or not create_video_id:
        raise WorkflowTemplateError("Subgraph is missing WanImageToVideo or CreateVideo node.")

    prompt[wan_node_id]["inputs"]["start_image"] = [load_id, 0]

    top_save_widgets = top_save.get("widgets_values", [])
    if isinstance(top_save_widgets, list):
        filename_prefix = top_save_widgets[0] if len(top_save_widgets) > 0 else "video/ComfyUI"
        video_format = top_save_widgets[1] if len(top_save_widgets) > 1 else "auto"
        codec = top_save_widgets[2] if len(top_save_widgets) > 2 else "auto"
    else:
        filename_prefix = top_save_widgets.get("filename_prefix", "video/ComfyUI")
        video_format = top_save_widgets.get("format", "auto")
        codec = top_save_widgets.get("codec", "auto")

    save_id = str(top_save["id"])
    prompt[save_id] = {
        "class_type": "SaveVideo",
        "inputs": {
            "video": [create_video_id, 0],
            "filename_prefix": filename_prefix,
            "format": video_format,
            "codec": codec,
        },
    }
    return prompt


def load_workflow_template(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise WorkflowTemplateError(f"Workflow template not found: {path}")

    with path.open("r", encoding="utf-8") as fp:
        payload = json.load(fp)
    if not isinstance(payload, dict):
        raise WorkflowTemplateError("Workflow template must be a JSON object.")
    if "nodes" in payload and "links" in payload:
        return _graph_to_prompt(payload)
    return payload


def _sampler_uses_fixed_step_range(inputs: dict[str, Any]) -> bool:
    """KSamplerAdvanced high/low noise split: total `steps` must stay in sync with start/end indices."""
    return "start_at_step" in inputs and "end_at_step" in inputs


def build_mv_workflow(
    template: dict[str, Any],
    *,
    input_node_id: str,
    sampler_node_id: str,
    image_filename: str,
    steps: int,
    seed: int,
) -> dict[str, Any]:
    payload = deepcopy(template)
    try:
        payload[input_node_id]["inputs"]["image"] = image_filename
        sampler_inputs = payload[sampler_node_id]["inputs"]
        if "steps" in sampler_inputs and not _sampler_uses_fixed_step_range(sampler_inputs):
            sampler_inputs["steps"] = steps
        if "seed" in sampler_inputs:
            sampler_inputs["seed"] = seed
        if "noise_seed" in sampler_inputs:
            sampler_inputs["noise_seed"] = seed

        for optional_sampler_id in ("85", "86"):
            if optional_sampler_id in payload and optional_sampler_id != sampler_node_id:
                optional_inputs = payload[optional_sampler_id].get("inputs", {})
                if "steps" in optional_inputs and not _sampler_uses_fixed_step_range(optional_inputs):
                    optional_inputs["steps"] = steps
                if "noise_seed" in optional_inputs:
                    optional_inputs["noise_seed"] = seed
    except KeyError as exc:
        raise WorkflowTemplateError(
            "Template node mapping failed. Check COMFY_*_NODE_ID values."
        ) from exc
    return payload
