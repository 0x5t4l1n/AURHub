import asyncio
import logging
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, model_validator

from api.request_guard import require_local_origin, require_write_access
from api.routes import packages, updates
from api.routes.native import require_native
from utils.operation_output import MAX_OUTPUT, output_callback
from utils.sanitize import sanitize_package_name

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
logger = logging.getLogger(__name__)
Operation = Literal["install", "remove", "upgrade"]


class JobRequest(BaseModel):
    action: Operation
    package: str | None = None

    @model_validator(mode="after")
    def validate_package(self):
        if self.action == "upgrade":
            if self.package is not None:
                raise ValueError("A system upgrade does not accept a package name")
        else:
            self.package = sanitize_package_name(self.package or "")
            if self.package.startswith("-"):
                raise ValueError("A package name cannot start with a hyphen")
        return self


@dataclass
class Job:
    id: str
    request: JobRequest
    status: str = "queued"
    output: str = ""
    result: dict | None = None
    task: asyncio.Task | None = None

    def add_output(self, chunk: str):
        self.output = (self.output + chunk)[-MAX_OUTPUT:]

    def response(self):
        return {
            "id": self.id,
            "action": self.request.action,
            "package": self.request.package,
            "status": self.status,
            "output": self.output,
            "result": self.result,
        }


jobs: dict[str, Job] = {}
transaction_lock = asyncio.Lock()


async def run_job(job: Job):
    async with transaction_lock:
        job.status = "running"
        token = output_callback.set(job.add_output)
        try:
            match job.request.action:
                case "install":
                    result = await packages.install_package(job.request.package)
                case "remove":
                    result = await packages.remove_package(job.request.package)
                case "upgrade":
                    result = await updates.apply_updates()
            job.result = result
            job.status = "succeeded" if result["success"] else "failed"
        except HTTPException as exc:
            job.result = {"success": False, "message": str(exc.detail)}
            job.status = "failed"
        except Exception:
            logger.exception("Package job %s failed", job.id)
            job.result = {"success": False, "message": "Package operation failed"}
            job.status = "failed"
        finally:
            output_callback.reset(token)


async def shutdown():
    tasks = []
    for job in jobs.values():
        if job.task is not None and not job.task.done():
            if job.status == "queued":
                job.status = "cancelled"
                job.task.cancel()
            tasks.append(job.task)
    await asyncio.gather(*tasks, return_exceptions=True)
    jobs.clear()


def get_job(job_id: str) -> Job:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Package job not found")
    return job


@router.post("", status_code=202, dependencies=[Depends(require_write_access)])
async def start_job(request: JobRequest):
    if sum(job.status in ("queued", "running") for job in jobs.values()) >= 8:
        raise HTTPException(status_code=409, detail="The package operation queue is full")
    if len(jobs) >= 32:
        oldest_finished = next(job for job in jobs.values() if job.status not in ("queued", "running"))
        del jobs[oldest_finished.id]

    job = Job(uuid4().hex, request)
    jobs[job.id] = job
    job.task = asyncio.create_task(run_job(job))
    return job.response()


@router.get("/{job_id}", dependencies=[Depends(require_native), Depends(require_local_origin)])
async def read_job(job_id: str):
    return get_job(job_id).response()


@router.delete("/{job_id}", dependencies=[Depends(require_write_access)])
async def cancel_job(job_id: str):
    job = get_job(job_id)
    if job.status != "queued":
        raise HTTPException(status_code=409, detail="Only queued operations can be cancelled safely")
    job.status = "cancelled"
    if job.task is not None:
        job.task.cancel()
    return job.response()
