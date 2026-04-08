# test_workers.py
import asyncio
from db.redis_client import redis_client
from db.mongo_client import mongo_client
from models.job import JobResponse, JobRequest, JobType, JobStatus
from scheduler.dispatcher import dispatcher
from datetime import datetime
import uuid


async def seed_jobs() -> None:
    """Push a batch of test jobs into Redis"""
    jobs_to_submit = [
        (JobType.simulation, 9,  "chip-A100"),
        (JobType.lint,       5,  "chip-A100"),
        (JobType.timing,     7,  "chip-H100"),
        (JobType.simulation, 3,  "chip-H100"),
        (JobType.lint,       10, "chip-B200"),
        (JobType.simulation, 6,  "chip-B200"),
        (JobType.timing,     2,  "chip-A100"),
    ]

    print("Seeding jobs into Redis queue...\n")
    for job_type, priority, design_id in jobs_to_submit:
        job = JobResponse(
            job_id     = str(uuid.uuid4()),
            job_type   = job_type,
            status     = JobStatus.pending,
            priority   = priority,
            design_id  = design_id,
            retry_count= 0,
            created_at = datetime.utcnow(),
            updated_at = datetime.utcnow(),
        )
        await redis_client.enqueue_job(job)
        await mongo_client.insert_job(job)
        print(f"  Queued: {job_type.value:12} | priority {priority} | {design_id}")

    lengths = await redis_client.queue_lengths()
    print(f"\nQueue state: {lengths}\n")


async def print_final_stats() -> None:
    print("\n" + "="*50)
    print("FINAL STATS")
    print("="*50)

    mongo_stats = await mongo_client.get_stats()
    redis_stats = await redis_client.get_stats()
    workers     = await mongo_client.get_all_workers()

    print(f"\nJob outcomes (MongoDB):")
    for status, count in mongo_stats.items():
        print(f"  {status:12} : {count}")

    print(f"\nCounters (Redis):")
    for key, val in redis_stats.items():
        print(f"  {key:20} : {val}")

    print(f"\nWorker performance:")
    for w in workers:
        print(f"  {w.worker_id:30} | completed: {w.jobs_completed} | failed: {w.jobs_failed}")


async def main():
    # Connect to both stores
    await redis_client.connect()
    await mongo_client.connect()

    # Seed test jobs
    await seed_jobs()

    # Run dispatcher for 30 seconds then stop
    try:
        await asyncio.wait_for(dispatcher.start(), timeout=30)
    except asyncio.TimeoutError:
        await dispatcher.stop()

    # Print what happened
    await print_final_stats()

    # Cleanup
    await redis_client.disconnect()
    await mongo_client.disconnect()


asyncio.run(main())