import pytest

from app.services.comfy_progress import apply_comfy_ws_payload
from app.services.job_store import JobStore


@pytest.fixture
def store_with_job() -> tuple[JobStore, str]:
    js = JobStore()
    job = js.create(input_name="x.png", params={})
    js.update(job.job_id, progress_node_total=3, progress_node_index=0)
    return js, job.job_id


def test_bump_executing_increments_and_clears_message_when_total_known(store_with_job):
    js, jid = store_with_job
    js.bump_executing_node(jid, "10")
    j = js.get(jid)
    assert j is not None
    assert j.progress_node_index == 1
    assert j.progress_message == ""

    js.bump_executing_node(jid, "20")
    j = js.get(jid)
    assert j.progress_node_index == 2

    js.bump_executing_node(jid, None)
    j = js.get(jid)
    assert j.progress_node_index == 3
    assert j.progress_message == "写入结果…"


def test_bump_without_total_uses_node_label(store_with_job):
    js, jid = store_with_job
    js.update(jid, progress_node_total=None)
    js.bump_executing_node(jid, 86)
    j = js.get(jid)
    assert j.progress_node_index == 1
    assert "86" in j.progress_message


def test_apply_comfy_ws_executing_respects_prompt_id(store_with_job):
    js, jid = store_with_job
    apply_comfy_ws_payload(
        jid,
        "prompt-a",
        {"type": "executing", "data": {"prompt_id": "other", "node": "1"}},
        js,
    )
    assert js.get(jid).progress_node_index == 0

    apply_comfy_ws_payload(
        jid,
        "prompt-a",
        {"type": "executing", "data": {"prompt_id": "prompt-a", "node": "1"}},
        js,
    )
    assert js.get(jid).progress_node_index == 1


def test_apply_comfy_ws_execution_error(store_with_job):
    js, jid = store_with_job
    apply_comfy_ws_payload(
        jid,
        "p1",
        {
            "type": "execution_error",
            "data": {"prompt_id": "p1", "exception_message": "boom"},
        },
        js,
    )
    assert js.get(jid).progress_message == "boom"
