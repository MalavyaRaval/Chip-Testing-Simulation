# test_mongo.py
import asyncio
from db.mongo_client import mongo_client
from models.job import JobResponse, JobType, JobStatus
from models.worker import WorkerInfo, WorkerType, WorkerStatus
from datetime import datetime, UTC
import uuid

async def main():
    await mongo_client.connect()

    # Insert several jobs
    jobs = [
        JobResponse(
            job_id     = str(uuid.uuid4()),
            job_type   = JobType.simulation,
            status     = JobStatus.passed,
            priority   = 9,
            design_id  = "chip-A100",
            worker_id  = "worker-1",
            result     = {"coverage": "98.2%", "violations": 0},
            retry_count= 0,
            created_at = datetime.now(UTC),
            updated_at = datetime.now(UTC),
        ),
        JobResponse(
            job_id     = str(uuid.uuid4()),
            job_type   = JobType.lint,
            status     = JobStatus.failed,
            priority   = 5,
            design_id  = "chip-A100",
            worker_id  = "worker-2",
            error      = "DRC violation: metal spacing rule",
            retry_count= 2,
            created_at = datetime.now(UTC),
            updated_at = datetime.now(UTC),
        ),
        JobResponse(
            job_id     = str(uuid.uuid4()),
            job_type   = JobType.simulation,
            status     = JobStatus.passed,
            priority   = 3,
            design_id  = "chip-H100",
            worker_id  = "worker-1",
            result     = {"coverage": "95.1%", "violations": 2},
            retry_count= 0,
            created_at = datetime.now(UTC),
            updated_at = datetime.now(UTC),
        ),
    ]

    for job in jobs:
        await mongo_client.insert_job(job)
        print(f"Inserted job {job.job_id[:8]}... | {job.job_type} | {job.status}")

    print()

    # Query by status
    passed = await mongo_client.get_jobs_by_status(JobStatus.passed)
    print(f"Passed jobs: {len(passed)}")

    # Query by design
    a100_jobs = await mongo_client.get_jobs_by_design("chip-A100")
    print(f"A100 jobs: {len(a100_jobs)}")

    # Query by design + status
    a100_failed = await mongo_client.get_jobs_by_design("chip-A100", status=JobStatus.failed)
    print(f"A100 failed jobs: {len(a100_failed)}")
    if a100_failed:
        print(f"  Error: {a100_failed[0].error}")

    # Aggregation stats
    print()
    stats = await mongo_client.get_stats()
    print(f"Stats by status: {stats}")

    # Test update
    job_id = jobs[0].job_id
    await mongo_client.append_log(job_id, "Re-running for coverage improvement")
    updated = await mongo_client.get_job(job_id)
    print(f"\nLogs for job {job_id[:8]}...: {updated.logs}")

    # Upsert a worker
    worker = WorkerInfo(
        worker_id      = "worker-1",
        worker_type    = WorkerType.simulation,
        status         = WorkerStatus.idle,
        jobs_completed = 0,
    )
    await mongo_client.upsert_worker(worker)
    await mongo_client.increment_worker_stats("worker-1", passed=True)
    await mongo_client.increment_worker_stats("worker-1", passed=True)
    await mongo_client.increment_worker_stats("worker-1", passed=False)

    workers = await mongo_client.get_all_workers()
    print(f"\nWorker stats: completed={workers[0].jobs_completed}, failed={workers[0].jobs_failed}")

    await mongo_client.disconnect()

asyncio.run(main())