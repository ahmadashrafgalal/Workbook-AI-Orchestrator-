"""Durable job queue on PostgreSQL.

Jobs are rows; workers claim them with `FOR UPDATE SKIP LOCKED`, so any number of
worker replicas can run safely without Redis/RabbitMQ. Failed jobs retry with
exponential backoff; jobs whose worker died are reclaimed after a lease timeout.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import JSON, DateTime, Index, Integer, String, Text, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from workbook.core.db import Base, IdMixin, utcnow

LEASE = timedelta(minutes=15)


class Job(IdMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_run_at", "status", "run_at"),)

    kind: Mapped[str] = mapped_column(String(60), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | running | done | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(100))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def enqueue(session: AsyncSession, kind: str, payload: dict, *, max_attempts: int = 3) -> Job:
    """Add a job to the caller's transaction (it becomes visible to workers on commit)."""
    job = Job(kind=kind, payload=payload, max_attempts=max_attempts)
    session.add(job)
    return job


async def claim(session: AsyncSession, worker_id: str) -> Job | None:
    now = utcnow()
    job = await session.scalar(
        select(Job)
        .where(
            or_(
                (Job.status == "queued") & (Job.run_at <= now),
                (Job.status == "running") & (Job.locked_at < now - LEASE),  # worker died mid-job
            )
        )
        .order_by(Job.run_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    job.locked_at = now
    job.locked_by = worker_id
    await session.commit()
    return job


async def complete(session: AsyncSession, job_id: uuid.UUID) -> None:
    await session.execute(
        update(Job).where(Job.id == job_id).values(status="done", finished_at=utcnow(), locked_at=None, last_error=None)
    )
    await session.commit()


async def fail(session: AsyncSession, job: Job, error: str, *, retryable: bool) -> bool:
    """Record a failure. Returns True if the job will be retried."""
    retry = retryable and job.attempts < job.max_attempts
    values: dict = {"last_error": error[:4000], "locked_at": None, "locked_by": None}
    if retry:
        values |= {"status": "queued", "run_at": utcnow() + timedelta(seconds=15 * 2 ** (job.attempts - 1))}
    else:
        values |= {"status": "failed", "finished_at": utcnow()}
    await session.execute(update(Job).where(Job.id == job.id).values(**values))
    await session.commit()
    return retry
