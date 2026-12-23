import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from app.models import STEP_LABELS, Job, Profile, Step, StepKey

log = logging.getLogger(__name__)


FAILED = "Something went wrong building this profile. Try again."


class BusyError(Exception):
    pass


class JobStore:
    def __init__(self, max_running: int = 2, ttl_seconds: int = 1800):
        self.max_running = max_running
        self.ttl = ttl_seconds
        self.jobs: dict[str, Job] = {}
        self.finished: dict[str, float] = {}
        self.owners: dict[str, object] = {}
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_running)

    def start(self, fn: Callable[[Callable[[Step], None]], Profile], owner: object, keys: list[StepKey] | None = None,
              error: str = FAILED) -> str:
        with self.lock:
            now = time.monotonic()
            for job_id in [j for j, t in self.finished.items() if now - t >= self.ttl]:
                del self.jobs[job_id], self.finished[job_id], self.owners[job_id]
            if sum(j.status == "running" for j in self.jobs.values()) >= self.max_running:
                raise BusyError
            job_id = uuid.uuid4().hex
            steps = [Step(key=k, label=STEP_LABELS[k], state="pending") for k in keys or STEP_LABELS]
            self.jobs[job_id] = Job(id=job_id, status="running", steps=steps)
            self.owners[job_id] = owner
        self.pool.submit(self._run, job_id, fn, error)
        return job_id

    def _run(self, job_id: str, fn, error: str = FAILED) -> None:
        def on_step(step: Step) -> None:
            with self.lock:
                job = self.jobs[job_id]
                job.steps = [step if s.key == step.key else s for s in job.steps]

        try:
            profile = fn(on_step)
            update = {"status": "done", "profile": profile}
        except Exception:
            log.exception("profile job %s failed", job_id)
            update = {"status": "error", "error": error}
        with self.lock:
            self.jobs[job_id] = self.jobs[job_id].model_copy(update=update)
            self.finished[job_id] = time.monotonic()

    def get(self, job_id: str, owner: object) -> Job | None:
        with self.lock:
            job = self.jobs.get(job_id)
            return job.model_copy(deep=True) if job and self.owners[job_id] == owner else None
