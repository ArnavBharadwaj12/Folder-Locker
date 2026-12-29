"""Single-job background runner with UI event emission and progress."""

import threading
import time
import uuid


class JobRunner:
    def __init__(self, context):
        self.context = context
        self._lock = threading.Lock()
        self._jobs = {}

    def submit(self, name, func, *args, progress=False, **kwargs):
        with self._lock:
            for job in self._jobs.values():
                if job["status"] in ("queued", "running"):
                    return {"busy": True}
            job_id = uuid.uuid4().hex
            job = {
                "id": job_id,
                "name": name,
                "status": "queued",
                "progress": None,
                "result": None,
                "error": None,
                "created_at": time.time(),
            }
            self._jobs[job_id] = job

        def report(**payload):
            progress_payload = {"job_id": job_id, "name": name}
            progress_payload.update(payload)
            job["progress"] = progress_payload
            event = "job:started" if payload.get("started") else "job:progress"
            self.context.emit(event, progress_payload)
            return progress_payload

        def runner():
            job["status"] = "running"
            try:
                if progress:
                    result = func(*args, progress=report, **kwargs)
                else:
                    self.context.emit("job:started", {"job_id": job_id, "name": name})
                    result = func(*args, **kwargs)
                job["status"] = "done"
                job["result"] = result
                self.context.emit("job:done", {"job_id": job_id, "name": name, "result": result})
            except Exception as exc:
                job["status"] = "failed"
                job["error"] = type(exc).__name__
                self.context.emit("job:failed", {"job_id": job_id, "name": name, "error": "Operation failed."})

        thread = threading.Thread(target=runner, name=f"fl-job-{name}", daemon=True)
        thread.start()
        return {"busy": False, "job_id": job_id}

    def get(self, job_id):
        job = self._jobs.get(str(job_id))
        if job is None:
            return None
        return {
            "id": job["id"],
            "name": job["name"],
            "status": job["status"],
            "progress": job["progress"],
            "result": job["result"],
            "error": job["error"],
        }

    def has_running(self):
        with self._lock:
            return any(job["status"] in ("queued", "running") for job in self._jobs.values())

    def wait(self, job_id, timeout=120):
        deadline = time.time() + timeout
        while time.time() < deadline:
            job = self.get(job_id)
            if job and job["status"] in ("done", "failed"):
                return job
            time.sleep(0.05)
        return self.get(job_id)
