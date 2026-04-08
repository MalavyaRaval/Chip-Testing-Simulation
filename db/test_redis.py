# test_redis.py
import asyncio
from db.redis_client import redis_client
from models.job import JobResponse, JobRequest, JobType, JobStatus
from datetime import datetime, UTC
import uuid

async def main():
    # Connect
    await redis_client.connect()

    # Create a fake job
    job = JobResponse(
        job_id     = str(uuid.uuid4()),
        job_type   = JobType.simulation,
        status     = JobStatus.pending,
        priority   = 9,                   # high priority
        design_id  = "chip-A100",
        created_at = datetime.now(UTC),
        updated_at = datetime.now(UTC),
    )

    # Enqueue it
    await redis_client.enqueue_job(job)

    # Check queue lengths
    lengths = await redis_client.queue_lengths()
    print(f"Queue lengths: {lengths}")
    # → {'high': 1, 'medium': 0, 'low': 0}

    # Fetch it back
    fetched = await redis_client.get_job(job.job_id)
    print(f"Fetched job: {fetched.job_id} | status: {fetched.status}")

    # Dequeue it
    job_id = await redis_client.dequeue_job(timeout=2)
    print(f"Dequeued: {job_id}")

    # Queue should be empty now
    lengths = await redis_client.queue_lengths()
    print(f"Queue lengths after dequeue: {lengths}")
    # → {'high': 0, 'medium': 0, 'low': 0}

    # Test stats
    await redis_client.increment_stat("total_submitted")
    await redis_client.increment_stat("total_submitted")
    await redis_client.increment_stat("total_passed")
    stats = await redis_client.get_stats()
    print(f"Stats: {stats}")
    # → {'total_submitted': '2', 'total_passed': '1'}

    await redis_client.disconnect()

    

asyncio.run(main())