"""
Serialise package-manager write operations.

pacman holds /var/lib/pacman/db.lck while it runs, so a second write started
at the same time fails with "unable to lock database". Writes are therefore
never queued: a request that arrives while another write is running is
rejected immediately with OperationBusy.

The lock is an in-process asyncio.Lock, so it only serialises writes within one
server process. The shipped deployments (Dockerfile, compose.yaml and the
packaging launcher) run a single uvicorn worker. Do not run multiple workers
without replacing this with a cross-process lock, or pacman can still run
concurrently in two processes.
"""

import asyncio
from contextlib import asynccontextmanager


class OperationBusy(Exception):
    """Raised when another package write operation is already running."""


_write_lock = asyncio.Lock()


@asynccontextmanager
async def exclusive_write():
    """Hold the package write lock, or raise OperationBusy without waiting."""
    if _write_lock.locked():
        raise OperationBusy(
            "Another package operation is already in progress. "
            "Wait for it to finish, then try again."
        )
    async with _write_lock:
        yield
