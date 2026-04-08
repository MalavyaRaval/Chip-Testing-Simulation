from pydantic import BaseModel
from enum import Enum
from typing import List

class WorkerType(str, Enum):
    simulation = "simulation"
    lint = "lint"
    timing = "timing"

class WorkerStatus(str, Enum):
    idle = "idle"
    busy = "busy"
    offline = "offline"


class WorkerInfo(BaseModel):

    worker_id: str
    worker_type: WorkerType
    status: WorkerStatus = WorkerStatus.idle
    jobs_completed: int = 0
    jobs_failed: int = 0
    current_job_id: str | None = None