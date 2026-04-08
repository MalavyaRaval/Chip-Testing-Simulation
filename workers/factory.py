# workers/factory.py
from workers.base_worker import BaseWorker
from workers.simulation_worker import SimulationWorker
from workers.lint_worker import LintWorker
from workers.timing_worker import TimingWorker
from workers.formal_worker import FormalVerificationWorker
from models.job import JobType


class WorkerFactory:
    # Registry maps job type → worker class
    # Adding a new worker type = one line here, nothing else changes
    _registry: dict[JobType, type[BaseWorker]] = {
        JobType.simulation          : SimulationWorker,
        JobType.lint                : LintWorker,
        JobType.timing              : TimingWorker,
        JobType.formal_verification : FormalVerificationWorker,  # reuse sim worker for now
    }

    @classmethod
    def create(cls, job_type: JobType) -> BaseWorker:
        worker_class = cls._registry.get(job_type)
        if worker_class is None:
            raise ValueError(f"No worker registered for job type: {job_type}")
        return worker_class()

    @classmethod
    def register(cls, job_type: JobType, worker_class: type[BaseWorker]) -> None:
        """Allows dynamic registration of new worker types at runtime"""
        cls._registry[job_type] = worker_class