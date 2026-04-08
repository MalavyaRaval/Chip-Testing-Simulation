#!/usr/bin/env python3
# cli/submit_batch.py
"""
ChipForge Batch Job Submitter

Usage:
  python cli/submit_batch.py --design chip-A100 --types simulation lint timing --count 5
  python cli/submit_batch.py --design chip-H100 --types simulation --count 10 --priority 9
  python cli/submit_batch.py --file cli/batch_example.json
"""

import argparse
import asyncio
import json
import sys
import httpx                    # async HTTP client
from datetime import datetime


API_BASE = "http://localhost:8000"
API_KEY  = "MY-API-KEY"
HEADERS  = {
    "x-api-key"    : API_KEY,
    "Content-Type" : "application/json",
}


async def submit_job(client: httpx.AsyncClient, payload: dict) -> dict:
    """Submit one job, return the response"""
    resp = await client.post(f"{API_BASE}/jobs", json=payload, headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


async def submit_batch(jobs: list[dict]) -> None:
    """Submit all jobs concurrently"""
    print(f"\nSubmitting {len(jobs)} jobs to ChipForge...\n")
    start = datetime.now()

    async with httpx.AsyncClient(timeout=30) as client:
        tasks   = [submit_job(client, job) for job in jobs]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    success = 0
    failed  = 0
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            print(f"  ✗ Job {i+1}: {result}")
            failed += 1
        else:
            print(f"  ✓ {result['job_id'][:8]}... | {result['job_type']:12} | priority {result['priority']} | {result['design_id']}")
            success += 1

    duration = (datetime.now() - start).total_seconds()
    print(f"\nDone: {success} submitted, {failed} failed in {duration:.2f}s")


async def poll_until_complete(job_ids: list[str], interval: float = 2.0) -> None:
    """Poll job statuses until all are terminal (passed/failed)"""
    print(f"\nPolling {len(job_ids)} jobs...")
    terminal = {"passed", "failed"}

    async with httpx.AsyncClient(timeout=10) as client:
        remaining = set(job_ids)
        try:
            while remaining:
                await asyncio.sleep(interval)
                done_this_round = set()

                for job_id in list(remaining):
                    resp = await client.get(f"{API_BASE}/jobs/{job_id}", headers=HEADERS)
                    if resp.status_code == 200:
                        job = resp.json()
                        if job["status"] in terminal:
                            icon = "✓" if job["status"] == "passed" else "✗"
                            print(f"  {icon} {job_id[:8]}... → {job['status']}")
                            done_this_round.add(job_id)

                remaining -= done_this_round
                if remaining:
                    print(f"  ... {len(remaining)} jobs still running")

        except asyncio.CancelledError:
            print("\nPolling cancelled — exiting gracefully.")
        except KeyboardInterrupt:
            print("\nPolling interrupted by user — exiting gracefully.")

    print("All jobs complete or polling stopped.")


def parse_args():
    parser = argparse.ArgumentParser(description="ChipForge batch job submitter")
    group  = parser.add_mutually_exclusive_group(required=True)

    group.add_argument("--file", help="JSON file with list of job payloads")
    group.add_argument("--design", help="Design ID to test")

    parser.add_argument("--types",    nargs="+",
                        choices=["simulation", "lint", "timing", "formal_verification"],
                        default=["simulation"])
    parser.add_argument("--count",    type=int, default=1,
                        help="Jobs per type")
    parser.add_argument("--priority", type=int, default=5,
                        choices=range(1, 11), metavar="1-10")
    parser.add_argument("--poll",     action="store_true",
                        help="Wait and poll until all jobs complete")

    return parser.parse_args()


def build_jobs_from_args(args) -> list[dict]:
    jobs = []
    for job_type in args.types:
        for i in range(args.count):
            jobs.append({
                "job_type"  : job_type,
                "priority"  : args.priority,
                "design_id" : args.design,
                "config"    : {"batch_index": i},
            })
    return jobs


async def main():
    args = parse_args()

    if args.file:
        with open(args.file) as f:
            jobs = json.load(f)
        print(f"Loaded {len(jobs)} jobs from {args.file}")
    else:
        jobs = build_jobs_from_args(args)

    # Submit all jobs concurrently
    async with httpx.AsyncClient(timeout=30) as client:
        tasks   = [submit_job(client, job) for job in jobs]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    job_ids = []
    success = failed = 0
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            print(f"  ✗ Job {i+1}: {result}")
            failed += 1
        else:
            print(f"  ✓ {result['job_id'][:8]}... | {result['job_type']:12} | priority {result['priority']}")
            job_ids.append(result["job_id"])
            success += 1

    print(f"\nSubmitted: {success} ok, {failed} failed")

    if args.poll and job_ids:
        await poll_until_complete(job_ids)


if __name__ == "__main__":
    asyncio.run(main())