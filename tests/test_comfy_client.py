import pytest
import respx
from httpx import Response

from app.services.comfy_client import ComfyClient


@pytest.mark.asyncio
@respx.mock
async def test_submit_prompt_returns_prompt_id():
    client = ComfyClient(base_url="http://localhost:8188")
    route = respx.post("http://localhost:8188/prompt").mock(
        return_value=Response(200, json={"prompt_id": "abc-123"})
    )

    prompt_id = await client.submit_prompt({"1": {"inputs": {}}})
    assert route.called
    assert prompt_id == "abc-123"
