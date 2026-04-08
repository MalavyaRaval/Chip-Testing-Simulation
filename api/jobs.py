# api/jobs.py
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Query
from typing import Optional
from datetime import datetime
import uuid

from models.job import JobRequest, JobResponse, JobStatus, JobType
from db.redis_client import RedisClient
from db.mongo_client import MongoClient
from api.dependencies import verify_api_key, get_redis, get_mongo

router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
    dependencies=[Depends(verify_api_key)]   # all routes in this router require auth
)


@router.post("", response_model=JobResponse, status_code=202)
async def submit_job(
    job_req:          JobRequest,
    background_tasks: BackgroundTasks,
    redis:            RedisClient = Depends(get_redis),
    mongo:            MongoClient = Depends(get_mongo),
):
    """
    Submit a chip validation job.
    Returns 202 Accepted immediately — job runs asynchronously.
    """
    job = JobResponse(
        job_id      = str(uuid.uuid4()),
        job_type    = job_req.job_type,
        status      = JobStatus.pending,
        priority    = job_req.priority,
        design_id   = job_req.design_id,
        config      = job_req.config,
        retry_count = 0,
        logs        = [],
        created_at  = datetime.utcnow(),
        updated_at  = datetime.utcnow(),
    )

    # Persist immediately to MongoDB — source of truth
    await mongo.insert_job(job)

    # Push to Redis queue — dispatcher will pick it up
    await redis.enqueue_sorted(job)    # sorted set (precise priority)


    # Update stats counter
    await redis.increment_stat("total_submitted")

    return job   # client gets this instantly with status=pending


@router.get("", response_model=list[JobResponse])
async def list_jobs(
    status:    Optional[JobStatus] = Query(default=None),
    design_id: Optional[str]       = Query(default=None),
    limit:     int                 = Query(default=20, ge=1, le=100),
    mongo:     MongoClient         = Depends(get_mongo),
):
    """
    List jobs with optional filters.
    - ?status=failed
    - ?design_id=chip-A100
    - ?status=passed&design_id=chip-H100
    """
    if design_id:
        return await mongo.get_jobs_by_design(design_id, status=status, limit=limit)
    elif status:
        return await mongo.get_jobs_by_status(status, limit=limit)
    else:
        return await mongo.get_recent_jobs(limit=limit)


@router.get("/stats")
async def get_stats(
    redis: RedisClient = Depends(get_redis),
    mongo: MongoClient = Depends(get_mongo),
):
    """Combined stats from Redis (live counters) and MongoDB (historical)"""
    queue_lengths = await redis.queue_lengths()
    redis_stats   = await redis.get_stats()
    mongo_stats   = await mongo.get_stats()

    return {
        "queue"      : queue_lengths,
        "counters"   : redis_stats,
        "by_status"  : mongo_stats,
    }


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    redis:  RedisClient = Depends(get_redis),
    mongo:  MongoClient = Depends(get_mongo),
):
    """
    Get job status. Checks Redis first (fast), falls back to MongoDB.
    This is the cache-aside pattern:
      1. Check cache (Redis)
      2. If miss, check DB (MongoDB)
      3. Optionally repopulate cache (we skip this for simplicity)
    """
    # Hot path — job is recent and still in Redis
    job = await redis.get_job(job_id)
    if job:
        return job

    # Cold path — job expired from Redis, fetch from MongoDB
    job = await mongo.get_job(job_id)
    if job:
        return job

    raise HTTPException(status_code=404, detail=f"Job {job_id} not found")


@router.delete("/{job_id}", status_code=204)
async def cancel_job(
    job_id: str,
    redis:  RedisClient = Depends(get_redis),
    mongo:  MongoClient = Depends(get_mongo),
):
    """
    Cancel a pending job.
    Only works if job hasn't been picked up yet (status=pending).
    """
    job = await mongo.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job.status != JobStatus.pending:
        raise HTTPException(
            status_code=409,    # 409 Conflict
            detail=f"Cannot cancel job with status '{job.status}'. Only pending jobs can be cancelled."
        )

    await mongo.update_job_status(job_id, JobStatus.failed, error="Cancelled by user")
    # Note: job_id may still be in Redis queue — dispatcher will skip it
    # because status != pending when it picks it up