"""
Updates API routes for ArchStore.
Handles update checking and applying updates.
"""

from fastapi import APIRouter, Depends, HTTPException
from api.routes.native import require_native
from services import package_service

router = APIRouter(prefix="/api/updates", tags=["updates"])


@router.get("/check", dependencies=[Depends(require_native)])
async def check_updates():
    """Check for available package updates (pacman + AUR)."""
    try:
        updates = await package_service.check_updates()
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

        async def _run_command(cmd):
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            completion = asyncio.create_task(proc.communicate())
            try:
                stdout, stderr = await asyncio.shield(completion)
            except asyncio.CancelledError:
                # Let the package manager finish its transaction and release its lock.
                await completion
                raise
            return (
                stdout.decode(errors="replace"),
                stderr.decode(errors="replace"),
                proc.returncode,
            )

        # Run system update via yay (handles both pacman and AUR)
        stdout, stderr, code = await _run_command(
            ["yay", "-Syu", "--noconfirm"]
        )

        return {
            "success": code == 0,
            "message": stdout if code == 0 else stderr,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update failed: {str(e)}")
