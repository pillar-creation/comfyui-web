from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx


class ComfyAPIError(RuntimeError):
    pass


@dataclass
class ComfyClient:
    base_url: str
    timeout_sec: int = 30

    async def health(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_sec, trust_env=False) as client:
                resp = await client.get(f"{self.base_url}/system_stats")
        except httpx.RequestError as exc:
            raise ComfyAPIError(
                f"Cannot reach ComfyUI at {self.base_url}. Please start ComfyUI and verify COMFY_BASE_URL."
            ) from exc
        if resp.status_code >= 400:
            raise ComfyAPIError(f"ComfyUI unavailable: {resp.status_code}")

    async def submit_prompt(self, workflow: dict[str, Any], client_id: str | None = None) -> str:
        payload: dict[str, Any] = {"prompt": workflow}
        if client_id:
            payload["client_id"] = client_id
        try:
            async with httpx.AsyncClient(timeout=self.timeout_sec, trust_env=False) as client:
                resp = await client.post(f"{self.base_url}/prompt", json=payload)
        except httpx.RequestError as exc:
            raise ComfyAPIError(
                f"Cannot reach ComfyUI at {self.base_url}. Please start ComfyUI and verify COMFY_BASE_URL."
            ) from exc
        if resp.status_code >= 400:
            raise ComfyAPIError(f"Submit prompt failed: {resp.status_code} {resp.text[:400]}")
        data = resp.json()
        prompt_id = data.get("prompt_id")
        if not prompt_id:
            raise ComfyAPIError("ComfyUI response missing prompt_id.")
        return str(prompt_id)

    async def fetch_history(self, prompt_id: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_sec, trust_env=False) as client:
                resp = await client.get(f"{self.base_url}/history/{prompt_id}")
        except httpx.RequestError as exc:
            raise ComfyAPIError(
                f"Cannot reach ComfyUI at {self.base_url}. Please start ComfyUI and verify COMFY_BASE_URL."
            ) from exc
        if resp.status_code >= 400:
            raise ComfyAPIError(f"Fetch history failed: {resp.status_code} {resp.text[:400]}")
        return resp.json()

    @staticmethod
    def extract_video_file(
        history_payload: dict[str, Any], save_node_id: str
    ) -> tuple[str, str, str]:
        prompt_data = history_payload.get(next(iter(history_payload), ""), {})
        outputs = prompt_data.get("outputs", {})
        node_output = outputs.get(save_node_id, {})

        videos = (
            node_output.get("gifs")
            or node_output.get("videos")
            or node_output.get("images")
            or []
        )
        if not videos:
            raise ComfyAPIError("No video output found in history.")

        file_item = videos[0]
        filename = file_item.get("filename")
        subfolder = file_item.get("subfolder", "")
        file_type = file_item.get("type", "output")
        if not filename:
            raise ComfyAPIError("History output missing filename.")
        return str(subfolder), str(filename), str(file_type)

    async def fetch_view_binary(self, subfolder: str, filename: str, file_type: str = "output") -> bytes:
        params = {"filename": filename}
        if subfolder:
            params["subfolder"] = subfolder
        if file_type:
            params["type"] = file_type
        try:
            async with httpx.AsyncClient(timeout=self.timeout_sec, trust_env=False) as client:
                resp = await client.get(f"{self.base_url}/view", params=params)
        except httpx.RequestError as exc:
            raise ComfyAPIError(
                f"Cannot reach ComfyUI at {self.base_url}. Please start ComfyUI and verify COMFY_BASE_URL."
            ) from exc
        if resp.status_code >= 400:
            raise ComfyAPIError(f"Fetch output file failed: {resp.status_code} {resp.text[:400]}")
        return resp.content


def safe_result_path(root: Path, filename: str) -> Path:
    final_path = root / filename
    final_path.parent.mkdir(parents=True, exist_ok=True)
    return final_path
