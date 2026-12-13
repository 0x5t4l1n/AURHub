import logging
from time import monotonic
from collections.abc import Awaitable, Callable

from database.db import db

logger = logging.getLogger(__name__)


async def record_operation(action: str, name: str | None, operation: Callable[[], Awaitable[dict]]) -> dict:
    started = monotonic()
    success = False
    try:
        result = await operation()
        success = bool(result["success"])
        return result
    finally:
        duration = round((monotonic() - started) * 1000)
        logger.info("Package operation %s package=%s success=%s duration_ms=%d", action, name, success, duration)
        try:
            await db.record_operation(action, name, success, duration)
        except Exception:
            logger.exception("Could not persist package operation history")
