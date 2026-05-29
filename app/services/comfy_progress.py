from __future__ import annotations

from typing import Any

import websockets


def comfy_ws_url(base_url: str, client_id: str) -> str:
    base = base_url.rstrip("/")
    if base.startswith("https://"):
        ws_base = "wss://" + base[len("https://") :]
    elif base.startswith("http://"):
        ws_base = "ws://" + base[len("http://") :]
    else:
        ws_base = "ws://" + base
    return f"{ws_base}/ws?clientId={client_id}"


def apply_comfy_ws_payload(
    job_id: str,
    expected_prompt_id: str,
    payload: dict[str, Any],
    job_store: Any,
) -> None:
    if not expected_prompt_id:
        return

    mtype = payload.get("type")
    data = payload.get("data") or {}
    if not isinstance(data, dict):
        return

    if mtype == "execution_error":
        if str(data.get("prompt_id", "")) != str(expected_prompt_id):
            return
    elif mtype == "executing":
        ep = data.get("prompt_id")
        if ep is not None and str(ep) != str(expected_prompt_id):
            return

    if mtype == "executing":
        node = data.get("node")
        job_store.bump_executing_node(job_id, node)
    elif mtype == "execution_error":
        err = data.get("exception_message") or data.get("message") or "执行出错"
        job_store.update(job_id, progress_message=str(err)[:200])


async def pump_ws_to_queue(ws: Any, queue: Any) -> None:
    try:
        async for message in ws:
            if isinstance(message, str):
                await queue.put(message)
    except Exception:
        pass
