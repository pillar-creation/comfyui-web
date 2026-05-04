from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    comfy_base_url: str
    comfy_workflow_template: Path
    comfy_input_node_id: str
    comfy_sampler_node_id: str
    comfy_save_node_id: str
    comfy_input_dir: Path
    upload_dir: Path
    result_dir: Path
    max_upload_mb: int
    job_timeout_sec: int
    job_poll_interval_sec: float
    result_keep_days: int
    result_keep_count: int


def load_settings() -> Settings:
    root_dir = Path(__file__).resolve().parents[1]
    local_template = root_dir / "data" / "workflows" / "image_to_video_mv.template.json"
    comfy_default_workflow = (
        root_dir.parent / "comfyui" / "user" / "default" / "workflows" / "Image to Video (mv).json"
    )
    default_template = comfy_default_workflow if comfy_default_workflow.exists() else local_template

    return Settings(
        comfy_base_url=os.getenv("COMFY_BASE_URL", "http://127.0.0.1:8188").rstrip("/"),
        comfy_workflow_template=Path(
            os.getenv("COMFY_WORKFLOW_TEMPLATE", str(default_template))
        ),
        comfy_input_node_id=os.getenv("COMFY_INPUT_NODE_ID", "120"),
        comfy_sampler_node_id=os.getenv("COMFY_SAMPLER_NODE_ID", "86"),
        comfy_save_node_id=os.getenv("COMFY_SAVE_NODE_ID", "121"),
        comfy_input_dir=Path(
            os.getenv(
                "COMFY_INPUT_DIR",
                str(root_dir.parent / "comfyui" / "input"),
            )
        ),
        upload_dir=Path(os.getenv("UPLOAD_DIR", str(root_dir / "data" / "uploads"))),
        result_dir=Path(os.getenv("RESULT_DIR", str(root_dir / "data" / "results"))),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "20")),
        job_timeout_sec=int(os.getenv("JOB_TIMEOUT_SEC", "3600")),
        job_poll_interval_sec=float(os.getenv("JOB_POLL_INTERVAL_SEC", "1.5")),
        result_keep_days=int(os.getenv("RESULT_KEEP_DAYS", "3")),
        result_keep_count=int(os.getenv("RESULT_KEEP_COUNT", "200")),
    )
