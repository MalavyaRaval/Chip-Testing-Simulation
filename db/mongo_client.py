# db/mongo_client.py
from motor.motor_asyncio import AsyncIOMotorClient
from typing import Optional
from datetime import datetime, UTC
from models.job import JobResponse, JobStatus
from models.worker import WorkerInfo
from config import settings


class MongoClient:
    def __init__(self):
        self._client: Optional[AsyncIOMotorClient] = None
        self._db = None
        self.jobs = None        # jobs collection
        self.workers = None     # workers collection

    async def connect(self):
        """Call at app startup"""
        self._client = AsyncIOMotorClient(settings.MONGO_URI)
        self._db     = self._client[settings.MONGO_DB]
        self.jobs    = self._db["jobs"]
        self.workers = self._db["workers"]

        # Create indexes — critical for query performance
        await self._create_indexes()
        print("✓ MongoDB connected")

    async def disconnect(self):
        """Call at app shutdown"""
        if self._client:
            self._client.close()
            print("✓ MongoDB disconnected")

    async def _create_indexes(self):
        """
        Indexes make queries fast. Without an index, MongoDB scans
        every document (collection scan) — O(n).
        With an index, it's O(log n) like a binary search tree.
        """
        # We'll frequently query by status and design_id
        await self.jobs.create_index("status")
        await self.jobs.create_index("design_id")
        await self.jobs.create_index("priority")

        # Compound index — for queries like "all failed jobs for chip A100"
        await self.jobs.create_index([("design_id", 1), ("status", 1)])

        # TTL index — MongoDB auto-deletes documents after 30 days
        # This keeps the collection from growing forever
        await self.jobs.create_index(
            "created_at",
            expireAfterSeconds=30 * 24 * 3600   # 30 days
        )

    # -------------------------
    # JOB OPERATIONS
    # -------------------------

    def _job_to_doc(self, job: JobResponse) -> dict:
        """Convert Pydantic model to MongoDB document"""
        doc = job.model_dump()
        doc["_id"] = doc.pop("job_id")  # use job_id as MongoDB _id
        return doc

    def _doc_to_job(self, doc: dict) -> JobResponse:
        """Convert MongoDB document back to Pydantic model"""
        doc["job_id"] = doc.pop("_id")  # rename _id back to job_id
        return JobResponse(**doc)

    async def insert_job(self, job: JobResponse) -> None:
        """Persist a new job to MongoDB"""
        doc = self._job_to_doc(job)
        await self.jobs.insert_one(doc)

    async def get_job(self, job_id: str) -> Optional[JobResponse]:
        """Fetch a single job by ID"""
        doc = await self.jobs.find_one({"_id": job_id})
        if doc is None:
            return None
        return self._doc_to_job(doc)

    async def update_job_status(
        self,
        job_id:    str,
        status:    JobStatus,
        worker_id: Optional[str] = None,
        result:    Optional[dict] = None,
        error:     Optional[str] = None,
    ) -> None:
        """Update job status and optional fields atomically"""
        update = {
            "$set": {
                "status":     status,
                "updated_at": datetime.now(UTC),
            }
        }

        if worker_id is not None:
            update["$set"]["worker_id"] = worker_id

        if result is not None:
            update["$set"]["result"] = result

        if error is not None:
            update["$set"]["error"] = error
        else:
            update["$unset"] = {"error": ""}   # clear error on success

        await self.jobs.update_one({"_id": job_id}, update)

    async def increment_retry(self, job_id: str) -> int:
        """Increment retry count, return new value"""
        result = await self.jobs.find_one_and_update(
            {"_id": job_id},
            {
                "$inc": {"retry_count": 1},
                "$set": {
                    "status":     JobStatus.retrying,
                    "updated_at": datetime.now(UTC),
                }
            },
            return_document=True   # return the document AFTER update
        )
        return result["retry_count"] if result else 0

    async def append_log(self, job_id: str, message: str) -> None:
        """Append a log entry to the job's log array"""
        await self.jobs.update_one(
            {"_id": job_id},
            {
                "$push": {"logs": f"{datetime.now(UTC).isoformat()} — {message}"},
                "$set":  {"updated_at": datetime.now(UTC)}
            }
        )

    # -------------------------
    # QUERY OPERATIONS
    # -------------------------

    async def get_recent_jobs(self, limit: int = 20) -> list[JobResponse]:
        """Return most recently created jobs (any status)"""
        cursor = self.jobs.find().sort("created_at", -1).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [self._doc_to_job(d) for d in docs]

    async def get_jobs_by_status(
        self,
        status: JobStatus,
        limit: int = 50
    ) -> list[JobResponse]:
        """Fetch all jobs with a given status"""
        cursor = self.jobs.find({"status": status}).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [self._doc_to_job(d) for d in docs]

    async def get_jobs_by_design(
        self,
        design_id: str,
        status: Optional[JobStatus] = None,
        limit: int = 50
    ) -> list[JobResponse]:
        """Fetch all jobs for a chip design, optionally filtered by status"""
        query = {"design_id": design_id}
        if status:
            query["status"] = status      # adds to query only if provided

        cursor = self.jobs.find(query).sort("created_at", -1).limit(limit)
        # sort -1 = descending = most recent first
        docs = await cursor.to_list(length=limit)
        return [self._doc_to_job(d) for d in docs]

    async def get_stats(self) -> dict:
        """
        Aggregation pipeline — GROUP BY status
        Now also computes average priority per status
        """
        pipeline = [
            {
                "$group": {
                    "_id": "$status",
                    "count": {"$sum": 1},
                    "avg_priority": {"$avg": "$priority"}
                }
            },
            {
                "$sort": {"_id": 1}
            }
        ]

        cursor = self.jobs.aggregate(pipeline)
        results = await cursor.to_list(length=100)

        return {
            r["_id"]: {
                "count": r["count"],
                "avg_priority": round(r["avg_priority"], 2) if r["avg_priority"] is not None else None
            }
            for r in results
        }
    # -------------------------
    # WORKER OPERATIONS
    # -------------------------

    async def upsert_worker(self, worker: WorkerInfo) -> None:
        """
        upsert = update if exists, insert if not.
        This way workers re-register on restart without duplicates.
        """
        await self.workers.update_one(
            {"_id": worker.worker_id},
            {"$set": worker.model_dump()},
            upsert=True                    # create if doesn't exist
        )

    async def increment_worker_stats(
        self,
        worker_id: str,
        passed: bool
    ) -> None:
        field = "jobs_completed" if passed else "jobs_failed"
        await self.workers.update_one(
            {"_id": worker_id},
            {"$inc": {field: 1}}
        )

    async def get_all_workers(self) -> list[WorkerInfo]:
        docs = await self.workers.find().to_list(length=100)
        for d in docs:
            d["worker_id"] = d.pop("_id")
        return [WorkerInfo(**d) for d in docs]


# Singleton instance
mongo_client = MongoClient()