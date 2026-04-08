# workers/lint_worker.py
from workers.base_worker import BaseWorker
from models.job import JobResponse
from models.worker import WorkerType
import asyncio
import random


class LintWorker(BaseWorker):

    @property
    def worker_type(self) -> WorkerType:
        return WorkerType.lint

    async def _run_job(self, job: JobResponse) -> dict:
        """
        Simulates a design rule check (DRC) / lint run.
        In reality this would invoke tools like Spyglass or Questa CDC.
        """
        print(f"  ⚙ [{self.worker_id}] Running lint check for {job.design_id}...")

        duration = random.uniform(1.0, 3.0)
        await asyncio.sleep(duration)

        if random.random() < 0.15:
            raise RuntimeError("DRC violation: metal spacing rule in block CLK_DIV")

        warnings = random.randint(0, 12)
        return {
            "rule_violations"  : 0,
            "warnings"         : warnings,
            "checks_run"       : random.randint(200, 500),
            "wall_time_s"      : round(duration, 2),
            "tool"             : "Spyglass-2024.12",
        }