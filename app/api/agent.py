"""Submit research jobs and poll their persisted execution traces."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.core.clients import get_chat_model
from app.schemas.agent import RunRequest
from app.tasks.jobs import create_job, execute_job, get_job_status

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/run", status_code=202)
async def run_agent_task(req: RunRequest, background_tasks: BackgroundTasks):
    get_chat_model()
    job = await create_job("agent", req.model_dump())
    background_tasks.add_task(execute_job, job["job_id"])
    return {"job_id": job["job_id"], "status": job["status"]}


@router.get("/jobs/{job_id}")
async def agent_job_status(job_id: UUID):
    job = await get_job_status(str(job_id))
    if job is None or job.get("kind") != "agent":
        raise HTTPException(status_code=404, detail="研究任务不存在")
    return job
