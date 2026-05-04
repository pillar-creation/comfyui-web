from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class JobRecord:
    job_id: str
    status: str
    created_at: datetime
    updated_at: datetime
    input_name: str
    params: dict[str, Any]
    prompt_id: str | None = None
    error: str | None = None
    result_relpath: str | None = None
    result_filename: str | None = None
    finished_at: datetime | None = None
    progress_percent: int | None = None
    progress_message: str = ""


@dataclass
class JobStore:
    _jobs: dict[str, JobRecord] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def create(self, input_name: str, params: dict[str, Any]) -> JobRecord:
        with self._lock:
            job_id = uuid4().hex
            now = utc_now()
            job = JobRecord(
                job_id=job_id,
                status="queued",
                created_at=now,
                updated_at=now,
                input_name=input_name,
                params=params,
            )
            self._jobs[job_id] = job
            return job

    def get(self, job_id: str) -> JobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job_id: str, **fields: Any) -> JobRecord | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            for key, value in fields.items():
                setattr(job, key, value)
            job.updated_at = utc_now()
            return job
