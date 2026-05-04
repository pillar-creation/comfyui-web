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


def progress_from_nodes(nodes: dict[str, Any]) -> tuple[int | None, str]:
    best_ratio = 0.0
    label = ""
    for nid, state in nodes.items():
        mx = float(state.get("max") or 0)
        if mx <= 0:
            continue
        val = float(state.get("value") or 0)
        ratio = min(1.0, val / mx)
        if ratio >= best_ratio:
            best_ratio = ratio
            disp = state.get("display_node_id") or state.get("real_node_id") or nid
            label = f"节点 {disp}: {int(val)}/{int(mx)}"
    if best_ratio <= 0:
        return None, label
    return int(100 * best_ratio), label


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

    if mtype in ("progress_state", "execution_error"):
        if str(data.get("prompt_id", "")) != str(expected_prompt_id):
            return
    elif mtype == "executing":
        ep = data.get("prompt_id")
        if ep is not None and str(ep) != str(expected_prompt_id):
            return

    if mtype == "progress_state":
        pct, msg = progress_from_nodes(data.get("nodes") or {})
        updates: dict[str, Any] = {}
        if pct is not None:
            updates["progress_percent"] = pct
        if msg:
            updates["progress_message"] = msg
        elif pct is not None:
            updates["progress_message"] = f"进度 {pct}%"
        if updates:
            job_store.update(job_id, **updates)
    elif mtype == "executing":
        node = data.get("node")
        if node is None:
            job_store.update(job_id, progress_message="写入结果…")
        else:
            job_store.update(job_id, progress_message=f"执行节点 {node}…")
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
