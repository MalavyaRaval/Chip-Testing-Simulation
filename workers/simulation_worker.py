# workers/sim_worker.py
from workers.base_worker import BaseWorker
from models.job import JobResponse
from models.worker import WorkerType
import asyncio
import random


class SimulationWorker(BaseWorker):

    @property
    def worker_type(self) -> WorkerType:
        return WorkerType.simulation

    async def _run_job(self, job: JobResponse) -> dict:
        """
        Simulates a chip simulation run.
        In reality this would invoke an EDA tool like VCS or Xcelium.
        """
        print(f"  ⚙ [{self.worker_id}] Running simulation for {job.design_id}...")

        # Simulate variable execution time (2-5 seconds)
        duration = random.uniform(2.0, 5.0)
        await asyncio.sleep(duration)

        # Simulate occasional failures (20% chance)
        if random.random() < 0.2:
            raise RuntimeError(f"Simulation timeout after {duration:.1f}s")

        # Return realistic-looking simulation results
        return {
            "coverage_pct"  : round(random.uniform(94.0, 99.9), 2),
            "violations"    : random.randint(0, 3),
            "sim_cycles"    : random.randint(100_000, 10_000_000),
            "wall_time_s"   : round(duration, 2),
            "tool"          : "VCS-2024.09",
        }