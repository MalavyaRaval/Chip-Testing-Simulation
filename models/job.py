from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum
from datetime import datetime, UTC
import uuid

class JobType(str, Enum):
    simulation = "simulation"
    lint = "lint"
    timing = "timing"
    formal_verification = "formal_verification"

class JobStatus(str, Enum):

    pending = "Pending"
    running = "Running"
    passed = "passed"
    failed = "failed"
    retrying = "retrying"

class JobRequest(BaseModel):
    job_type: JobType
    priority: int = Field(default=1, ge=1, le=10)
    design_id: str
    config: Optional[dict] = None


class JobResponse(BaseModel):
    job_id: str
    job_type: JobType
    status: JobStatus
    priority: int
    design_id: str
    worker_id: Optional[str] = None
    result: Optional[dict] = None
    config: Optional[dict] = None #
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    retry_count: int = 0
    logs: list[str] = Field(default_factory=list)

    @classmethod
    def from_request(cls, req: JobRequest) -> "JobResponse":
        return cls(
            job_id     = str(uuid.uuid4()),
            job_type   = req.job_type,
            status     = JobStatus.pending,
            priority   = req.priority,
            design_id  = req.design_id,
            config     = req.config,
            created_at = datetime.now(UTC),
            updated_at = datetime.now(UTC),
            retry_count=0
        )
