# main.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import time

from db.redis_client import redis_client
from db.mongo_client import mongo_client
from scheduler.dispatcher import dispatcher
from api import jobs, workers


# ------------------------------------------
# Lifespan — startup and shutdown logic
# ------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- STARTUP ----
    print("\n" + "="*50)
    print("  ChipForge starting up...")
    print("="*50)

    # Connect to both stores
    await redis_client.connect()
    await mongo_client.connect()

    # Start dispatcher as a background asyncio task
    # It runs concurrently with FastAPI — doesn't block requests
    dispatch_task = asyncio.create_task(dispatcher.start())
    print("="*50 + "\n")

    yield   # app is live and serving requests here

    # ---- SHUTDOWN ----
    print("\n" + "="*50)
    print("  ChipForge shutting down...")
    print("="*50)

    await dispatcher.stop()
    dispatch_task.cancel()

    await redis_client.disconnect()
    await mongo_client.disconnect()
    print("="*50 + "\n")

# Add inside lifespan, after dispatcher task creation:

async def delayed_job_flusher():
    """Periodically promote delayed jobs back into the main queue"""
    while True:
        await asyncio.sleep(2)
        try:
            promoted = await redis_client.flush_delayed_jobs()
            if promoted:
                print(f"  ↑ Flushed {promoted} delayed job(s) into queue")
        except Exception as e:
            print(f"  Flusher error: {e}")

flush_task = asyncio.create_task(delayed_job_flusher())

# Cancel it in shutdown section alongside dispatch_task:
flush_task.cancel()


# ------------------------------------------
# App
# ------------------------------------------
app = FastAPI(
    title       = "ChipForge",
    description = "Distributed chip validation job scheduler",
    version     = "1.0.0",
    lifespan    = lifespan,
)


# ------------------------------------------
# Middleware
# ------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins  = ["*"],
    allow_methods  = ["*"],
    allow_headers  = ["*"],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start    = time.time()
    response = await call_next(request)
    duration = (time.time() - start) * 1000
    print(f"  {request.method:6} {request.url.path:40} → {response.status_code} ({duration:.1f}ms)")
    return response


# ------------------------------------------
# Global exception handler
# ------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    print(f"  Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": str(exc)}
    )


# ------------------------------------------
# Routes
# ------------------------------------------
app.include_router(jobs.router)
app.include_router(workers.router)

@app.get("/health", tags=["system"])
async def health():
    """Health check — used by Kubernetes liveness probes"""
    return {"status": "ok", "service": "chipforge"}

@app.get("/", tags=["system"])
async def root():
    return {
        "service" : "ChipForge",
        "version" : "1.0.0",
        "docs"    : "/docs",
    }