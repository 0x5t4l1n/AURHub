"""Enforce desktop-only operations at the API boundary."""

from fastapi import HTTPException

from container_mode import CONTAINER_MODE


def require_native():
    if CONTAINER_MODE:
        raise HTTPException(
            status_code=403,
            detail="Host package management is unavailable in container mode.",
        )
