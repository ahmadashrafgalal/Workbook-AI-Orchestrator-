"""Background worker: runs queued jobs with bounded concurrency.

    python -m workbook.worker.main

Scale horizontally by running more replicas; the queue guarantees each job runs once at a time.
"""

import asyncio
import contextlib
import logging
import os
import signal
import socket
from collections.abc import Awaitable, Callable

import workbook.models  # noqa: F401
from workbook.core.config import get_settings
from workbook.core.db import dispose_engine, session_factory
from workbook.core.logging import configure_logging
from workbook.infrastructure import queue
from workbook.infrastructure.llm.http import close_http_client
from workbook.modules.documents import analysis, training
from workbook.modules.documents.service import READ_JOB
from workbook.modules.knowledge import ingestion
from workbook.modules.knowledge.service import INGEST_JOB

log = logging.getLogger("workbook.worker")

Handler = Callable[[dict], Awaitable[None]]
FailureHook = Callable[[dict, str], Awaitable[None]]

HANDLERS: dict[str, tuple[Handler, FailureHook | None]] = {
    INGEST_JOB: (ingestion.ingest_document, ingestion.on_final_failure),
    READ_JOB: (training.read_file_job, None),
    training.TRAIN_JOB: (training.train_job, training.on_train_failure),
    analysis.ANALYZE_JOB: (analysis.analyze_job, analysis.on_analyze_failure),
}


HOUSEKEEPING_SECONDS = 600


async def run_one(worker_id: str) -> bool:
    """Claim and run one job. Returns False when the queue is empty."""
    async with session_factory()() as session:
        job = await queue.claim(session, worker_id)
    if job is None:
        return False
    handler, on_failure = HANDLERS.get(job.kind, (None, None))
    log.info("Running job", extra={"job_id": str(job.id), "kind": job.kind, "attempt": job.attempts})
    try:
        if handler is None:
            raise LookupError(f"No handler for job kind {job.kind!r}")
        await handler(job.payload)
    except Exception as exc:  # job failures must never kill the worker
        message = f"{type(exc).__name__}: {exc}"
        async with session_factory()() as session:
            retried = await queue.fail(session, job, message, retryable=handler is not None)
        log.warning("Job failed", extra={"job_id": str(job.id), "error": message, "will_retry": retried})
        if not retried and on_failure:
            await on_failure(job.payload, message)
        return True
    async with session_factory()() as session:
        await queue.complete(session, job.id)
    return True


async def loop(worker_id: str, stop: asyncio.Event) -> None:
    poll = get_settings().worker_poll_seconds
    while not stop.is_set():
        try:
            busy = await run_one(worker_id)
        except Exception:
            log.exception("Worker loop error")
            busy = False
        if not busy:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=poll)


async def housekeeping(stop: asyncio.Event) -> None:
    """Delete analysed documents after their retention period."""
    while not stop.is_set():
        try:
            if deleted := await analysis.delete_expired():
                log.info("Deleted expired document results", extra={"count": deleted})
        except Exception:
            log.exception("Housekeeping error")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=HOUSEKEEPING_SECONDS)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    stop = asyncio.Event()
    running = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):  # Windows
            running.add_signal_handler(sig, stop.set)
    base_id = f"{socket.gethostname()}:{os.getpid()}"
    log.info("Worker started", extra={"concurrency": settings.worker_concurrency})
    await asyncio.gather(
        housekeeping(stop), *(loop(f"{base_id}:{i}", stop) for i in range(settings.worker_concurrency))
    )
    await close_http_client()
    await dispose_engine()
    log.info("Worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
