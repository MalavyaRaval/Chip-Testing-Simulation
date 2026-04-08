# workers/timing_worker.py
from workers.base_worker import BaseWorker
from models.job import JobResponse
from models.worker import WorkerType
import asyncio
import random


class TimingWorker(BaseWorker):

    @property
    def worker_type(self) -> WorkerType:
        return WorkerType.timing

    async def _run_job(self, job: JobResponse) -> dict:
        """
        Simulates static timing analysis (STA).
        In reality this would invoke tools like PrimeTime or Tempus.
        """
        print(f"  ⚙ [{self.worker_id}] Running timing analysis for {job.design_id}...")

        duration = random.uniform(3.0, 8.0)
        await asyncio.sleep(duration)

        if random.random() < 0.1:
            raise RuntimeError("Setup timing violation: path CLK→FF_OUT slack -0.3ns")

        worst_slack = random.uniform(-0.1, 2.5)
        return {
            "worst_negative_slack_ns" : round(worst_slack, 3),
            "timing_met"              : worst_slack >= 0,
            "critical_paths"          : random.randint(1, 10),
            "wall_time_s"             : round(duration, 2),
            "tool"                    : "PrimeTime-2024.12",
        }