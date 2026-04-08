# test_stress.py
import asyncio
import httpx
import random
import time
from datetime import datetime

API_BASE = "http://localhost:8000"
HEADERS  = {
    "x-api-key"    : "MY-API-KEY",
    "Content-Type" : "application/json",
}

DESIGNS    = ["chip-A100", "chip-H100", "chip-B200", "chip-GB200"]
JOB_TYPES  = ["simulation", "lint", "timing", "formal_verification"]


async def submit_one(client: httpx.AsyncClient, i: int) -> dict | None:
    payload = {
        "job_type"  : random.choice(JOB_TYPES),
        "priority"  : random.randint(1, 10),
        "design_id" : random.choice(DESIGNS),
        "config"    : {"stress_index": i},
    }
    try:
        resp = await client.post(f"{API_BASE}/jobs", json=payload, headers=HEADERS)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"  Submit {i} failed: {e}")
        return None


async def get_stats(client: httpx.AsyncClient) -> dict:
    try:
        resp = await client.get(f"{API_BASE}/jobs/stats", headers=HEADERS)
        return resp.json()
    except:
        return {}


async def run_stress_test(total_jobs: int = 50, batch_size: int = 10):
    print(f"\n{'='*60}")
    print(f"  CHIPFORGE STRESS TEST — {total_jobs} jobs, batches of {batch_size}")
    print(f"{'='*60}\n")

    submitted = 0
    failed    = 0
    start     = time.time()

    async with httpx.AsyncClient(timeout=30) as client:

        # Submit in batches
        for batch_start in range(0, total_jobs, batch_size):
            batch_end  = min(batch_start + batch_size, total_jobs)
            batch_nums = range(batch_start, batch_end)

            tasks   = [submit_one(client, i) for i in batch_nums]
            results = await asyncio.gather(*tasks)

            ok = sum(1 for r in results if r is not None)
            submitted += ok
            failed    += (len(results) - ok)
            print(f"  Batch {batch_start//batch_size + 1}: {ok}/{len(results)} submitted")

            # Brief pause between batches — don't hammer the API
            await asyncio.sleep(0.5)

        submit_time = time.time() - start
        print(f"\n  Submitted {submitted} jobs in {submit_time:.2f}s")
        print(f"  Throughput: {submitted/submit_time:.1f} jobs/sec\n")

        # Poll stats every 5 seconds until queue drains
        print("  Waiting for jobs to complete...\n")
        prev_completed = 0

        for _ in range(60):       # max 5 minutes
            await asyncio.sleep(5)
            stats = await get_stats(client)

            queue      = stats.get("queue", {})
            by_status  = stats.get("by_status", {})
            counters   = stats.get("counters", {})

            total_queued = sum(queue.values())
            passed       = sum(by_status.get("passed", {}).values())
            failed_jobs  = sum(by_status.get("failed", {}).values())
            running      = by_status.get("running", 0)
            completed    = passed + failed_jobs

            elapsed = time.time() - start
            print(
                f"  t={elapsed:5.0f}s | "
                f"queued={total_queued:3} | "
                f"running={running:2} | "
                f"passed={passed:3} | "
                f"failed={failed_jobs:2} | "
                f"rate={completed/elapsed:.1f}/s"
            )

            if total_queued == 0 and running == 0 and completed >= submitted * 0.9:
                break

            prev_completed = completed

        # Final report
        final_stats = await get_stats(client)
        elapsed     = time.time() - start

        print(f"\n{'='*60}")
        print(f"  FINAL RESULTS")
        print(f"{'='*60}")
        print(f"  Total submitted : {submitted}")
        print(f"  Total elapsed   : {elapsed:.1f}s")
        print(f"  Avg throughput  : {submitted/elapsed:.2f} jobs/sec")
        print(f"\n  Job outcomes:")
        for status, counts in sorted(final_stats.get("by_status", {}).items()):
            if isinstance(counts, dict):
                total_count = int(sum(counts.values()))
                bar = "█" * total_count
                print(f"    {status:12} {total_count:4}  {bar}")
                for job_type, c in counts.items():
                    c_int = int(c)
                    print(f"      {job_type:12} {c_int:4}  {'█'*c_int}")
            else:
                total_count = int(counts)
                print(f"    {status:12} {total_count:4}  {'█'*total_count}")
        print(f"\n  Queue remaining : {final_stats.get('queue', {})}")
        print(f"{'='*60}\n")


if __name__ == "__main__":
    asyncio.run(run_stress_test(total_jobs=50, batch_size=10))