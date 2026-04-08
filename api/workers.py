# api/workers.py
from fastapi import APIRouter, Depends
from models.worker import WorkerInfo
from db.redis_client import RedisClient
from db.mongo_client import MongoClient
from api.dependencies import verify_api_key, get_redis, get_mongo

router = APIRouter(
    prefix="/workers",
    tags=["workers"],
    dependencies=[Depends(verify_api_key)]
)


@router.get("", response_model=list[WorkerInfo])
async def list_workers(
    mongo: MongoClient = Depends(get_mongo),
):
    """All registered workers and their current stats"""
    return await mongo.get_all_workers()


@router.get("/live")
async def live_worker_status(
    redis: RedisClient = Depends(get_redis),
):
    """
    Real-time worker status from Redis.
    Faster than MongoDB for live dashboards.
    """
    return await redis.get_all_workers()