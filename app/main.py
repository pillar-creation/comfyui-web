from __future__ import annotations

import asyncio
import contextlib
import json
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import websockets
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import Settings, load_settings
from app.services.comfy_client import ComfyAPIError, ComfyClient
from app.services.comfy_progress import apply_comfy_ws_payload, comfy_ws_url, pump_ws_to_queue
from app.services.job_store import JobRecord, JobStore
from app.services.workflow_mv import (
    WorkflowTemplateError,
    build_mv_workflow,
    load_workflow_template,
)

app = FastAPI(title="ComfyUI Image-to-Video Web")
settings: Settings = load_settings()
job_store = JobStore()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
app.mount("/files", StaticFiles(directory=str(settings.result_dir)), name="files")


def _cleanup_results() -> None:
    settings.result_dir.mkdir(parents=True, exist_ok=True)
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.result_keep_days)
    files = sorted(
        [x for x in settings.result_dir.glob("*") if x.is_file()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for file_path in files[settings.result_keep_count :]:
        file_path.unlink(missing_ok=True)
    for file_path in files[: settings.result_keep_count]:
        ts = datetime.fromtimestamp(file_path.stat().st_mtime, tz=timezone.utc)
        if ts < cutoff:
            file_path.unlink(missing_ok=True)


async def _run_job(job: JobRecord, image_filename: str, steps: int, seed: int) -> None:
    client = ComfyClient(base_url=settings.comfy_base_url)
    job_store.update(
        job.job_id,
        status="running",
        progress_percent=None,
        progress_message="准备连接 ComfyUI…",
        progress_node_total=None,
        progress_node_index=0,
    )
    try:
        template = load_workflow_template(settings.comfy_workflow_template)
        workflow = build_mv_workflow(
            template,
            input_node_id=settings.comfy_input_node_id,
            sampler_node_id=settings.comfy_sampler_node_id,
            image_filename=image_filename,
            steps=steps,
            seed=seed,
        )
        client_id = uuid.uuid4().hex
        ws_url = comfy_ws_url(settings.comfy_base_url, client_id)

        async with websockets.connect(
            ws_url,
            max_size=2**26,
            ping_interval=20,
            ping_timeout=120,
        ) as ws:
            try:
                await asyncio.wait_for(ws.recv(), timeout=15.0)
            except asyncio.TimeoutError as exc:
                raise ComfyAPIError("ComfyUI WebSocket 连接超时。") from exc

            job_store.update(
                job.job_id,
                progress_message="已连接，提交任务…",
                progress_node_total=len(workflow),
                progress_node_index=0,
            )
            prompt_id = await client.submit_prompt(workflow, client_id=client_id)
            job_store.update(
                job.job_id,
                prompt_id=prompt_id,
                progress_message="",
            )

            msg_queue: asyncio.Queue[str] = asyncio.Queue()
            pump_task = asyncio.create_task(pump_ws_to_queue(ws, msg_queue))

            start = datetime.now(timezone.utc)
            history: dict[str, Any] | None = None
            try:
                while True:
                    if (datetime.now(timezone.utc) - start).total_seconds() > settings.job_timeout_sec:
                        raise TimeoutError("ComfyUI generation timeout.")

                    while True:
                        try:
                            raw = msg_queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(payload, dict):
                            apply_comfy_ws_payload(job.job_id, prompt_id, payload, job_store)

                    hist = await client.fetch_history(prompt_id)
                    if prompt_id in hist:
                        history = hist
                        break

                    try:
                        raw = await asyncio.wait_for(
                            msg_queue.get(),
                            timeout=settings.job_poll_interval_sec,
                        )
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            pass
                        else:
                            if isinstance(payload, dict):
                                apply_comfy_ws_payload(job.job_id, prompt_id, payload, job_store)
                    except asyncio.TimeoutError:
                        pass
            finally:
                pump_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await pump_task

        if history is None:
            raise ComfyAPIError("ComfyUI history missing after run.")

        prompt_history = {prompt_id: history[prompt_id]}
        subfolder, filename, file_type = client.extract_video_file(
            prompt_history,
            save_node_id=settings.comfy_save_node_id,
        )
        binary = await client.fetch_view_binary(
            subfolder=subfolder,
            filename=filename,
            file_type=file_type,
        )

        out_name = f"{job.job_id}_{filename}"
        out_path = settings.result_dir / out_name
        out_path.write_bytes(binary)

        job_store.update(
            job.job_id,
            status="success",
            result_relpath=out_name,
            result_filename=filename,
            finished_at=datetime.now(timezone.utc),
            progress_percent=100,
            progress_message="完成",
        )
        _cleanup_results()
    except (ComfyAPIError, WorkflowTemplateError, TimeoutError, ValueError) as exc:
        job_store.update(job.job_id, status="failed", error=str(exc), finished_at=datetime.now(timezone.utc))
    except Exception as exc:  # pragma: no cover - safety net
        job_store.update(job.job_id, status="failed", error=f"Unexpected error: {exc}", finished_at=datetime.now(timezone.utc))


@app.on_event("startup")
async def on_startup() -> None:
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.result_dir.mkdir(parents=True, exist_ok=True)


@app.get("/health")
async def health() -> dict[str, str]:
    client = ComfyClient(base_url=settings.comfy_base_url)
    await client.health()
    return {"status": "ok"}


@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"request": request, "max_upload_mb": settings.max_upload_mb},
    )


@app.post("/jobs")
async def create_job(
    request: Request,
    image: UploadFile = File(...),
    steps: int = Form(24),
    seed: int = Form(0),
):
    if not image.filename:
        raise HTTPException(status_code=400, detail="Image filename is required.")
    content_type = image.content_type or ""
    if content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(status_code=400, detail="Only png/jpeg/webp files are supported.")
    if steps < 1 or steps > 80:
        raise HTTPException(status_code=400, detail="Steps must be in [1, 80].")
    if seed < 0:
        raise HTTPException(status_code=400, detail="Seed must be >= 0.")

    upload_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{Path(image.filename).name}"
    upload_path = settings.upload_dir / upload_name

    size_limit = settings.max_upload_mb * 1024 * 1024
    with upload_path.open("wb") as fp:
        total = 0
        while True:
            chunk = await image.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > size_limit:
                upload_path.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail=f"File exceeds {settings.max_upload_mb}MB limit.")
            fp.write(chunk)

    comfy_input_dir = settings.comfy_input_dir
    comfy_input_dir.mkdir(parents=True, exist_ok=True)
    comfy_image_name = f"web_{upload_name}"
    shutil.copy2(upload_path, comfy_input_dir / comfy_image_name)

    job = job_store.create(input_name=upload_name, params={"steps": steps, "seed": seed})
    asyncio.create_task(_run_job(job, image_filename=comfy_image_name, steps=steps, seed=seed))
    return RedirectResponse(url=f"/jobs/{job.job_id}", status_code=303)


@app.get("/jobs/{job_id}")
async def job_detail(request: Request, job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return templates.TemplateResponse(
        request=request,
        name="job.html",
        context={"request": request, "job": job},
    )


@app.get("/download/{job_id}")
async def download_job(job_id: str):
    job = job_store.get(job_id)
    if not job or not job.result_relpath:
        raise HTTPException(status_code=404, detail="Result not available.")
    target = settings.result_dir / job.result_relpath
    if not target.exists():
        raise HTTPException(status_code=404, detail="Result file missing.")
    return FileResponse(path=target, filename=job.result_filename or target.name)
