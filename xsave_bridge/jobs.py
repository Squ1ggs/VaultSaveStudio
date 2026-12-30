"""Single-flight background jobs for long download/upload work."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"
    message: str = ""
    progress: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None


class JobRunner:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._job: Job | None = None

    def current(self) -> Job | None:
        with self._lock:
            return self._job

    def start(self, kind: str, fn: Callable[[Job], dict[str, Any] | None]) -> Job:
        with self._lock:
            if self._job and self._job.status in {"queued", "running"}:
                raise RuntimeError("Another job is already running")
            job = Job(id=uuid.uuid4().hex, kind=kind, status="queued")
            self._job = job

        def runner() -> None:
            with self._lock:
                job.status = "running"
            try:

                def note(message: str, data: dict[str, Any] | None = None) -> None:
                    safe = _public_progress_data(data)
                    with self._lock:
                        job.message = message
                        job.progress.append({"message": message, "data": safe})
                        if len(job.progress) > 200:
                            del job.progress[:-200]

                # Attach helper for call sites that expect progress callbacks.
                job.note = note  # type: ignore[attr-defined]
                result = fn(job)
                with self._lock:
                    job.status = "done"
                    job.result = result or {}
                    job.message = "done"
            except Exception as exc:
                with self._lock:
                    job.status = "error"
                    job.error = str(exc)
                    job.message = "error"
                    job.progress.append({"message": "error", "data": {"detail": str(exc)}})

        threading.Thread(target=runner, name=f"xsave-job-{job.id}", daemon=True).start()
        return job


def _public_progress_data(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    blocked = {"trace", "traceback", "stack", "token", "authorization", "signature"}
    return {k: v for k, v in data.items() if str(k).lower() not in blocked}
