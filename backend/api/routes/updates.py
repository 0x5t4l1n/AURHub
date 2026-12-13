"""
Updates API routes for ArchStore.
Handles update checking and applying updates.
"""

import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException
from api.routes.native import require_native
from services import package_service

router = APIRouter(prefix="/api/updates", tags=["updates"])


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


@router.get("/check", dependencies=[Depends(require_native)])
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


@router.post("/apply", dependencies=[Depends(require_native)])
async def apply_updates():
    """Apply all available updates. This is a long-running operation."""
    try:
        import asyncio
        from utils.sanitize import sanitize_package_name

        async def _run_command(cmd, timeout=600):
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            return stdout.decode(), stderr.decode(), proc.returncode

        # Run system update via yay (handles both pacman and AUR)
        stdout, stderr, code = await _run_command(
            ["yay", "-Syu", "--noconfirm"], timeout=600
        )

        return {
            "success": code == 0,
            "message": stdout if code == 0 else stderr,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update failed: {str(e)}")
