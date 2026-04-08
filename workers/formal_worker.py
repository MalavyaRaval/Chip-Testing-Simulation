# workers/formal_worker.py
import asyncio
import random
from datetime import datetime, UTC
from workers.base_worker import BaseWorker
from models.job import JobType, JobStatus
from db.mongo_client import mongo_client

class FormalVerificationWorker(BaseWorker):
    """
    Simulates a formal verification run.
    Runs for 5-10 seconds, 25% chance of failure.
    """

    async def run_job(self, job):
        await mongo_client.append_log(job.job_id, "Starting formal verification")
        # Simulate work
        duration = random.uniform(5, 10)
        await asyncio.sleep(duration)

        # Randomly fail 25% of the time
        if random.random() < 0.25:
            await mongo_client.update_job_status(job.job_id, JobStatus.failed)
            await mongo_client.append_log(job.job_id, "Formal verification FAILED")
            return False

        await mongo_client.update_job_status(job.job_id, JobStatus.passed)
        await mongo_client.append_log(job.job_id, "Formal verification PASSED")
        return True