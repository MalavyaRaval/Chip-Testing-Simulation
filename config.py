from pydantic_settings import BaseSettings

class Settings(BaseSettings):

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_JOB_QUEUE: str = "chipforge:jobs"
    REDIS_WORKER_QUEUE: str = "chipforge:workers"
    REDIS_WORKER_STATUS: str = "chipforge:worker_status"  # <--- add this

    MONGO_URI: str = "mongodb://localhost:27017"
    MONGO_DB: str = "chipforge"

    API_KEY: str = "MY-API-KEY"
    MAX_WORKERS: int = 3

    class Config:
        env_file = ".env"

settings = Settings()