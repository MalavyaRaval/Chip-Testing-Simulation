# workers/base_worker.py
from abc import ABC, abstractmethod
from models.job import JobResponse, JobStatus
from models.worker import WorkerInfo, WorkerType, WorkerStatus
from db.redis_client import redis_client
from db.mongo_client import mongo_client
from datetime import datetime
import asyncio
import uuid


class BaseWorker(ABC):
    MAX_RETRIES = 5

    def __init__(self):
        self.worker_id  = f"{self.worker_type.value}-{str(uuid.uuid4())[:8]}"
        self.info       = WorkerInfo(
            worker_id   = self.worker_id,
            worker_type = self.worker_type,
            status      = WorkerStatus.idle,
        )

    @property
    @abstractmethod
    def worker_type(self) -> WorkerType:
        """Every subclass must declare its type"""
        pass

    @abstractmethod
    async def _run_job(self, job: JobResponse) -> dict:
        """
        Core job logic. Must return a result dict on success.
        Must raise an exception on failure.
        Subclasses implement this — base class handles everything else.
        """
        pass

    # ------------------------------------------
    # This is the PUBLIC method — called by dispatcher
    # Handles status updates, retries, persistence
    # Subclasses never override this
    # ------------------------------------------
    async def execute(self, job: JobResponse) -> None:
        await self._set_status(WorkerStatus.busy, job.job_id)
        await self._mark_running(job)

        try:
            result = await self._run_job(job)          # subclass logic runs here
            await self._mark_passed(job, result)

        except Exception as e:
            await self._handle_failure(job, str(e))

        finally:
            await self._set_status(WorkerStatus.idle, None)

    # ------------------------------------------
    # Status helpers
    # ------------------------------------------
    async def _mark_running(self, job: JobResponse) -> None:
        await mongo_client.update_job_status(
            job.job_id, JobStatus.running, worker_id=self.worker_id
        )
        await mongo_client.append_log(job.job_id, f"Picked up by {self.worker_id}")
        job.status = JobStatus.running
        await redis_client.update_job(job)

    async def _mark_passed(self, job: JobResponse, result: dict) -> None:
        await mongo_client.update_job_status(
            job.job_id, JobStatus.passed,
            worker_id=self.worker_id, result=result
        )
        await mongo_client.append_log(job.job_id, f"Passed — {result}")
        await mongo_client.increment_worker_stats(self.worker_id, passed=True)
        await redis_client.increment_stat("total_passed")
        print(f"  ✓ [{self.worker_id}] Job {job.job_id[:8]}... PASSED")

    async def _handle_failure(self, job: JobResponse, error: str) -> None:
        retry_count = await mongo_client.increment_retry(job.job_id)
        await mongo_client.append_log(
            job.job_id, f"Attempt {retry_count} failed — {error}"
        )

        if retry_count < self.MAX_RETRIES:
            # Exponential backoff: 2s, 4s, 8s
            delay = 2 ** retry_count
            job.status      = JobStatus.retrying
            job.retry_count = retry_count
            await redis_client.enqueue_with_delay(job, delay_seconds=delay)
            print(f"  ↺ [{self.worker_id}] Job {job.job_id[:8]}... RETRYING in {delay}s ({retry_count}/{self.MAX_RETRIES})")
        else:
            await mongo_client.update_job_status(
                job.job_id, JobStatus.failed,
                error=f"Failed after {self.MAX_RETRIES} attempts: {error}"
            )
            await mongo_client.increment_worker_stats(self.worker_id, passed=False)
            await redis_client.increment_stat("total_failed")
            print(f"  ✗ [{self.worker_id}] Job {job.job_id[:8]}... FAILED permanently")
            
    async def _set_status(
        self,
        status: WorkerStatus,
        current_job_id: str | None
    ) -> None:
        self.info.status         = status
        self.info.current_job_id = current_job_id
        await redis_client.set_worker_status(self.worker_id, status.value)
        await mongo_client.upsert_worker(self.info)

    async def register(self) -> None:
        """Call when worker starts up"""
        await self._set_status(WorkerStatus.idle, None)
        print(f"  ✓ Worker registered: {self.worker_id}")

    async def deregister(self) -> None:
        """Call when worker shuts down"""
        self.info.status = WorkerStatus.offline
        await redis_client.set_worker_status(self.worker_id, WorkerStatus.offline.value)
        await mongo_client.upsert_worker(self.info)
        print(f"  Worker offline: {self.worker_id}")