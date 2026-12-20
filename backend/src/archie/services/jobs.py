"""In-memory asynchronous build jobs with an append-only event log.

Each job runs in a background thread. Clients follow progress by reading
events after a given index (used by the server-sent events endpoint).
Jobs are lost when the server restarts; builds themselves are persisted.
"""

import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from typing import Literal

JobStatus = Literal["running", "succeeded", "failed"]
MAX_JOBS = 100


class BuildInProgressError(RuntimeError):
    """Only one build of a project runs at a time."""

    def __init__(self, project_id: str, job_id: str | None) -> None:
        super().__init__(f"A build of {project_id} is already running.")
        self.project_id = project_id
        self.job_id = job_id  # None for a synchronous build.


class Job:
    def __init__(self, project_id: str, provider: str) -> None:
        self.id = uuid.uuid4().hex
        self.project_id = project_id
        self.provider = provider
        self.status: JobStatus = "running"
        self.events: list[dict[str, Any]] = []
        self.result: Any = None
        self._cond = threading.Condition()

    def emit(self, event: str, data: dict[str, Any]) -> None:
        with self._cond:
            self.events.append({"id": len(self.events), "type": event, "data": data})
            self._cond.notify_all()

    def finish(self, status: JobStatus, result: Any) -> None:
        with self._cond:
            self.status, self.result = status, result
            self._cond.notify_all()

    @property
    def done(self) -> bool:
        return self.status != "running"

    def events_after(self, index: int, timeout: float) -> list[dict[str, Any]]:
        """Events with id >= index, waiting up to timeout for new ones."""
        with self._cond:
            self._cond.wait_for(lambda: len(self.events) > index or self.done, timeout)
            return self.events[index:]


class JobManager:
    def __init__(self) -> None:
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()
        self._building: dict[str, str | None] = {}  # project -> job id

    def _claim(self, project_id: str, job_id: str | None) -> None:
        with self._lock:
            if project_id in self._building:
                raise BuildInProgressError(project_id, self._building[project_id])
            self._building[project_id] = job_id

    def _release(self, project_id: str) -> None:
        with self._lock:
            self._building.pop(project_id, None)

    @contextmanager
    def exclusive(self, project_id: str) -> Iterator[None]:
        """Hold the project's build slot for a synchronous build."""
        self._claim(project_id, None)
        try:
            yield
        finally:
            self._release(project_id)

    def start(
        self,
        project_id: str,
        provider: str,
        work: Callable[[Job], tuple[JobStatus, Any]],
    ) -> Job:
        job = Job(project_id, provider)
        self._claim(project_id, job.id)
        with self._lock:
            self._jobs[job.id] = job
            while len(self._jobs) > MAX_JOBS:
                self._jobs.popitem(last=False)

        def run() -> None:
            try:
                status, result = work(job)
            except Exception as exc:  # Never leave a job running forever.
                job.emit("build_error", {"message": f"Internal error: {exc}"})
                status, result = "failed", None
            self._release(project_id)
            job.finish(status, result)

        threading.Thread(
            target=run, name=f"archie-build-{job.id[:8]}", daemon=True
        ).start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)
