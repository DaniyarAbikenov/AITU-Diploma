"""The process that runs the periodic jobs when the web instances do not (JOBS_IN_WEB=0).

`python -m app.worker`. Any number of these may run: they compete for the leader lock (core/leader.py), the one that
holds it runs the jobs and the others wait and take over within WORKER_RETRY_SECONDS when it dies. The mail queue is
already a table (EmailOutbox), so nothing else is needed to share the work with the web."""
import asyncio
import logging
import os
import signal
import time
from contextlib import suppress

from sqlalchemy import inspect

from app.core import logs, monitoring
from app.core.config import settings
from app.core.db import engine
from app.core.leader import become_leader, resign
from app.main import start_jobs

log = logging.getLogger("worker")


def wait_for_schema(timeout: float = 300) -> None:
    """The web instance creates and migrates the tables at its start; the worker waits until they are there."""
    until = time.monotonic() + timeout
    while not inspect(engine).has_table("users"):
        if time.monotonic() > until:
            raise RuntimeError("the database has no tables: start the backend first")
        time.sleep(2)


async def run() -> None:
    logs.configure(settings.production)
    monitoring.init()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    retry = float(os.getenv("WORKER_RETRY_SECONDS", "30"))
    await asyncio.to_thread(wait_for_schema)  # the web instance migrates; the worker only reads
    while not stop.is_set():
        if await asyncio.to_thread(become_leader):
            break
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), retry)
    tasks = [] if stop.is_set() else start_jobs()
    log.info("worker: leader, %d jobs", len(tasks))
    await stop.wait()
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    resign()


if __name__ == "__main__":
    asyncio.run(run())
