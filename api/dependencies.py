# api/dependencies.py
from fastapi import Header, HTTPException, Depends
from db.redis_client import redis_client, RedisClient
from db.mongo_client import mongo_client, MongoClient
from config import settings


async def verify_api_key(x_api_key: str = Header(...)):
    """
    Validates API key from request header.
    Header name x-api-key maps to parameter x_api_key (FastAPI converts - to _)
    """
    if x_api_key != settings.API_KEY:
        raise HTTPException(
            status_code=403,
            detail="Invalid API key"
        )
    return x_api_key


def get_redis() -> RedisClient:
    return redis_client


def get_mongo() -> MongoClient:
    return mongo_client