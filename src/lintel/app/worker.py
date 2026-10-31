"""
The background worker: runs the thorough check for each queued job (Build Plan: a Postgres job
table plus one worker process, instead of Redis and Celery).

    THOROUGH_BACKEND=vlm:qwen3-vl:8b uv run python -m lintel.app.worker

Built but conditional (task T15): the thorough tier only stays if the evaluation shows the large
model beats the small one on hard negatives. With THOROUGH_BACKEND unset, no jobs are created.

On Postgres, jobs are claimed with SELECT ... FOR UPDATE SKIP LOCKED, so several workers could
run without taking the same job.
"""

import sys
import time
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from lintel.app import models, services
from lintel.app.config import get_settings
from lintel.app.db import make_engine, make_session_factory
from lintel.evaluation.backends import make_verifier

MAX_ATTEMPTS = 3
IDLE_SECONDS = 2.0


def claim_next_job(db: Session) -> models.Job | None:
    query = (
        select(models.Job).where(models.Job.status == "pending").order_by(models.Job.id).limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    job = db.scalar(query)
    if job is not None:
        job.status = "running"
        job.attempts += 1
        job.updated_at = datetime.now(UTC)
        db.commit()
    return job


def run_once(db: Session, verifier, storage_dir) -> bool:
    """Process one job. Returns False when there was nothing to do."""
    job = claim_next_job(db)
    if job is None:
        return False
    try:
        services.run_thorough_check(db, job, verifier, storage_dir)
        job.status = "done"
    except Exception as exc:  # one bad job must never take the worker down
        db.rollback()
        job = db.get(models.Job, job.id)
        job.last_error = f"{type(exc).__name__}: {exc}"
        job.status = "failed" if job.attempts >= MAX_ATTEMPTS else "pending"
    job.updated_at = datetime.now(UTC)
    db.commit()
    return True


def main() -> int:
    settings = get_settings()
    if not settings.thorough_backend:
        print("THOROUGH_BACKEND is not set; nothing to do.", file=sys.stderr)
        return 0
    verifier = make_verifier(settings.thorough_backend)
    session_factory = make_session_factory(make_engine(settings.database_url))
    print(f"Worker running the thorough check with {settings.thorough_backend}", flush=True)
    while True:
        with session_factory() as db:
            worked = run_once(db, verifier, settings.storage_dir)
        if not worked:
            time.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
