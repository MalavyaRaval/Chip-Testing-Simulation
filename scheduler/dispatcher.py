# scheduler/dispatcher.py
import asyncio
from db.redis_client import redis_client
from db.mongo_client import mongo_client
from workers.factory import WorkerFactory
from models.job import JobStatus
import signal


class Dispatcher:
    def __init__(self, max_concurrent_jobs: int = 5):
        self.max_concurrent = max_concurrent_jobs
        # Semaphore limits how many jobs run at the same time
        # Like a bouncer at a club — only N jobs inside at once
        self._semaphore     = asyncio.Semaphore(max_concurrent_jobs)
        self._running       = False
        self._active_tasks: set[asyncio.Task] = set()

    async def start(self) -> None:
        """Main loop — runs forever until stopped"""
        self._running = True
        print(f"\n🚀 Dispatcher started (max {self.max_concurrent} concurrent jobs)\n")

        while self._running:
            try:
                await self._dispatch_next()
            except Exception as e:
                print(f"  Dispatcher error: {e}")
                await asyncio.sleep(1)   # brief pause before retrying

    async def stop(self) -> None:
        self._running = False
        # Wait for all in-flight jobs to finish
        if self._active_tasks:
            print(f"  Waiting for {len(self._active_tasks)} active jobs to finish...")
            await asyncio.gather(*self._active_tasks, return_exceptions=True)
        print("  Dispatcher stopped")

    # async def _dispatch_next(self) -> None:
    #     """
    #     Acquire semaphore slot, dequeue one job, run it as a background task.
    #     The key insight: we acquire the semaphore BEFORE dequeuing.
    #     This means we only pull a job when we have capacity to run it.
    #     """
    #     await self._semaphore.acquire()         # blocks if N jobs already running

    #     job_id = await redis_client.dequeue_job(timeout=5)

    #     if job_id is None:
    #         # No jobs available — release slot and loop
    #         self._semaphore.release()
    #         return

    async def _dispatch_next(self) -> None:
        await self._semaphore.acquire()

        # Try sorted queue first (precise priority), fall back to bucketed lists
        job_id = await redis_client.dequeue_sorted()

        if job_id is None:
            # Fall back to bucketed list queues
            job_id = await redis_client.dequeue_job(timeout=5)

        if job_id is None:
            self._semaphore.release()
            return

        # Fetch full job data
        job = await redis_client.get_job(job_id)
        if job is None:
            # Job data expired from Redis — check MongoDB
            job = await mongo_client.get_job(job_id)

        if job is None:
            print(f"  Warning: job {job_id} not found anywhere — skipping")
            self._semaphore.release()
            return

        # Skip if already running/passed/failed (duplicate in queue)
        if job.status not in (JobStatus.pending, JobStatus.retrying):
            print(f"  Skipping {job_id[:8]}... — already {job.status}")
            self._semaphore.release()
            return

        # Create the right worker for this job type
        worker = WorkerFactory.create(job.job_type)

        # Run job as a concurrent asyncio task
        task = asyncio.create_task(
            self._run_with_cleanup(worker, job)
        )
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    async def _run_with_cleanup(self, worker, job) -> None:
        """Wraps worker execution — always releases the semaphore slot"""
        try:
            await worker.register()
            await worker.execute(job)
        except Exception as e:
            print(f"  Unhandled error in worker: {e}")
        finally:
            await worker.deregister()
            self._semaphore.release()     # always release — even if job crashed


# Single shared instance
dispatcher = Dispatcher(max_concurrent_jobs=5)