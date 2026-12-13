"""
Updates API routes for ArchStore.
Handles update checking and applying updates.
"""

import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException
from api.routes.native import require_native
from api.request_guard import guard_package_writes
from services import package_service
from api.models import OperationResult, UpdatesResult
from services.operation_history import record_operation
from services.operation_lock import OperationBusy, exclusive_write
from utils.subprocesses import run_command

router = APIRouter(dependencies=[Depends(guard_package_writes)], prefix="/api/updates", tags=["updates"])


UPDATE_CACHE_TTL = 120
_update_lock = asyncio.Lock()
_update_cache: tuple[float, list[dict]] | None = None


async def _load_updates(refresh: bool) -> list[dict]:
    global _update_cache
    requested_at = time.monotonic()
    async with _update_lock:
        if _update_cache is not None:
            checked_at, updates = _update_cache
            if checked_at >= requested_at or (
                not refresh and time.monotonic() - checked_at < UPDATE_CACHE_TTL
            ):
                return updates
        updates = await package_service.check_updates()
        _update_cache = (time.monotonic(), updates)
        return updates


@router.get("/check", response_model=UpdatesResult, dependencies=[Depends(require_native)])
async def check_updates(refresh: bool = False):
    """Check for available package updates (pacman + AUR)."""
    try:
        updates = await _load_updates(refresh)
        return {
            "results": updates,
            "count": len(updates),
            "pacman_count": sum(1 for u in updates if u["source"] == "pacman"),
            "aur_count": sum(1 for u in updates if u["source"] == "aur"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update check failed: {str(e)}")


@router.post("/apply", response_model=OperationResult)
async def apply_updates():
    """Upgrade official packages. AUR builds require interactive review."""
    global _update_cache

    async def upgrade():
        stdout, stderr, code = await run_command(
            ["pkexec", "pacman", "-Syu", "--noconfirm"], timeout=None
        )
        if code == 0:
            await package_service.db.clear_cache()
        return {"success": code == 0, "message": stdout if code == 0 else stderr}

    try:
        async with exclusive_write():
            result = await record_operation("upgrade", None, upgrade)
        _update_cache = None
        return result
    except OperationBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Update failed: {exc}")
