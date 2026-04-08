# db/redis_client.py
import redis.asyncio as aioredis
import json
from typing import Optional
from datetime import datetime, UTC
from models.job import JobResponse, JobStatus
from config import settings


# Priority buckets — maps priority int to queue key
def _queue_key(priority: int) -> str:
    if priority >= 8:
        return "chipforge:jobs:high"
    elif priority >= 4:
        return "chipforge:jobs:medium"
    else:
        return "chipforge:jobs:low"

def _job_key(job_id: str) -> str:
    return f"chipforge:job:{job_id}"


class RedisClient:
    def __init__(self):
        self._client: Optional[aioredis.Redis] = None

    async def connect(self):
        """Call this at app startup"""
        self._client = aioredis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            decode_responses=True,   # always return str, not bytes
        )
        await self._client.ping()    # verify connection
        print("✓ Redis connected")

    async def disconnect(self):
        """Call this at app shutdown"""
        if self._client:
            await self._client.close()
            print("✓ Redis disconnected")

    # Add to RedisClient class in db/redis_client.py

    SORTED_QUEUE = "chipforge:jobs:sorted"

    async def enqueue_sorted(self, job: JobResponse) -> None:
        """
        Enqueue using Redis Sorted Set.
        Score = negative priority so higher priority = lower score = popped first.
        Tiebreak by timestamp so earlier submissions win among equal priorities.
        """
        import time
        # Score trick: -priority * 1e12 + timestamp
        # This sorts by priority first, then submission time
        score = (-job.priority * 1_000_000_000_000) + time.time()

        await self._client.zadd(
            self.SORTED_QUEUE,
            {job.job_id: score}
        )

    async def dequeue_sorted(self) -> str | None:
        """
        Atomically pop the job with the lowest score (= highest priority).
        ZPOPMIN is atomic — safe with multiple concurrent workers.
        """
        result = await self._client.zpopmin(self.SORTED_QUEUE, count=1)
        if not result:
            return None
        job_id, score = result[0]
        return job_id

    async def sorted_queue_length(self) -> int:
        return await self._client.zcard(self.SORTED_QUEUE)

    async def peek_next_job(self) -> dict | None:
        """See what's next without removing it — useful for monitoring"""
        result = await self._client.zrange(
            self.SORTED_QUEUE, 0, 0, withscores=True
        )
        if not result:
            return None
        job_id, score = result[0]
        priority = int(-score // 1_000_000_000_000)
        return {"job_id": job_id, "priority": priority}

    # -------------------------
    # JOB QUEUE OPERATIONS
    # -------------------------

    async def enqueue_job(self, job: JobResponse) -> None:
        """Push job ID onto the correct priority queue, store full data as JSON"""
        queue = _queue_key(job.priority)
        job_key = _job_key(job.job_id)

        # Store full job data as JSON string, expires in 24 hours
        await self._client.setex(
            job_key,
            86400,                          # 86400 seconds = 24 hours
            job.model_dump_json(),          # Pydantic → JSON string
        )

        # Push just the job_id onto the priority queue
        await self._client.rpush(queue, job.job_id)
        print(f"  Enqueued job {job.job_id} → {queue}")

    async def dequeue_job(self, timeout: int = 5) -> Optional[str]:
        """
        Pop the highest priority job available.
        Checks high → medium → low queues in order.
        BLPOP blocks for `timeout` seconds if all queues are empty.
        Returns job_id or None.
        """
        queues = [
            "chipforge:jobs:high",
            "chipforge:jobs:medium",
            "chipforge:jobs:low",
        ]

        # BLPOP takes multiple keys — pops from first non-empty one
        # Returns (queue_name, value) or None if timeout reached
        result = await self._client.blpop(queues, timeout=timeout)

        if result is None:
            return None                     # no jobs available

        _, job_id = result                  # unpack (queue_name, job_id)
        return job_id

    async def get_job(self, job_id: str) -> Optional[JobResponse]:
        """Fetch full job data from Redis cache"""
        raw = await self._client.get(_job_key(job_id))
        if raw is None:
            return None
        return JobResponse.model_validate_json(raw)   # JSON → Pydantic

    async def update_job(self, job: JobResponse) -> None:
        """Overwrite job data in Redis (preserves TTL)"""
        job_key = _job_key(job.job_id)
        job.updated_at = datetime.now(UTC)

        # Get remaining TTL so we don't reset the expiry
        ttl = await self._client.ttl(job_key)
        if ttl < 0:
            ttl = 86400     # fallback if key has no TTL

        await self._client.setex(job_key, ttl, job.model_dump_json())

    async def queue_lengths(self) -> dict:
        """How many jobs are waiting in each queue"""
        high   = await self._client.llen("chipforge:jobs:high")
        medium = await self._client.llen("chipforge:jobs:medium")
        low    = await self._client.llen("chipforge:jobs:low")
        return {"high": high, "medium": medium, "low": low}

    # -------------------------
    # WORKER STATUS OPERATIONS
    # -------------------------

    async def set_worker_status(self, worker_id: str, status: str) -> None:
        """Update one worker's status in the workers hash"""
        await self._client.hset(settings.REDIS_WORKER_STATUS, worker_id, status)

    async def get_all_workers(self) -> dict:
        """Get all worker statuses as a dict"""
        return await self._client.hgetall(settings.REDIS_WORKER_STATUS)

    async def remove_worker(self, worker_id: str) -> None:
        await self._client.hdel(settings.REDIS_WORKER_STATUS, worker_id)

    # -------------------------
    # STATS OPERATIONS
    # -------------------------

    async def increment_stat(self, field: str, by: int = 1) -> None:
        """Atomically increment a stat counter — safe under concurrency"""
        await self._client.hincrby("chipforge:stats", field, by)

    async def get_stats(self) -> dict:
        return await self._client.hgetall("chipforge:stats")
    
    # db/redis_client.py (add inside RedisClient)
    async def clear_queues(self) -> None:
        """Delete all three priority queues — useful for testing."""
        queues = [
            "chipforge:jobs:high",
            "chipforge:jobs:medium",
            "chipforge:jobs:low",
        ]
        await self._client.delete(*queues)
        print("✓ All job queues cleared")

    async def job_exists(self, job_id: str) -> bool:
        """Check if a job key exists in Redis."""
        exists = await self._client.exists(_job_key(job_id))
        return exists == 1


# Single shared instance — Singleton pattern from Part 1
redis_client = RedisClient()