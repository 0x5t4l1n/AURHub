"""
AURHub Backend — Main Application
A lightweight package store API for Arch Linux.
"""

import asyncio
import logging
import sqlite3
import secrets
import sys
import os
from pathlib import Path

# Add backend directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from app_version import __version__
from database.db import db
from services import aur_service
from container_mode import CONTAINER_MODE
from api.routes import packages, updates, categories, settings, jobs
from api.routes.native import require_native
from api.request_guard import DEV_ORIGINS, LOCAL_HOSTS, require_local_origin, require_write_access


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle: startup and shutdown."""
    # Startup
    app.state.write_token = secrets.token_urlsafe(32)
    await db.connect()
    print("✓ Database connected")
    print("✓ AURHub backend ready")
    try:
        async with aur_service.lifespan():
            try:
                yield
            finally:
                await jobs.shutdown()
    finally:
        await db.close()
    print("✗ Database disconnected")


app = FastAPI(
    title="AURHub API",
    description="A lightweight package store API for Arch Linux combining pacman and AUR.",
    version=__version__,
    lifespan=lifespan,
)

# CORS — allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=DEV_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if not CONTAINER_MODE:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL_HOSTS), www_redirect=False)

# Mount route modules
app.include_router(packages.router)
app.include_router(updates.router)
app.include_router(categories.router)
app.include_router(settings.router)
app.include_router(jobs.router)


@app.get("/api/health")
async def health():
    """Detailed health check."""
    payload = {
        "mode": "container" if CONTAINER_MODE else "native",
        "status": "healthy",
        "database": "connected",
        "version": __version__,
    }
    try:
        await asyncio.wait_for(db.ping(), timeout=1)
    except (TimeoutError, sqlite3.Error, RuntimeError):
        logging.getLogger(__name__).warning("Database health check failed", exc_info=True)
        payload.update(status="degraded", database="unavailable")
        return JSONResponse(payload, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    return payload


@app.get("/api/write-token", dependencies=[Depends(require_native), Depends(require_local_origin)])
async def write_token(request: Request):
    from fastapi.responses import JSONResponse

    return JSONResponse(
        {"token": request.app.state.write_token},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/operations", dependencies=[Depends(require_native)])
async def recent_operations():
    return {"results": await db.recent_operations()}


@app.post("/api/cache/clear", dependencies=[Depends(require_write_access)])
async def clear_cache():
    """Clear all cached data."""
    await db.clear_cache()
    return {"status": "ok", "message": "Cache cleared"}


# Frontend Static Files Serving for Production / Desktop Launch
STATIC_DIR = "/usr/share/archstore/frontend"
if not os.path.exists(STATIC_DIR):
    STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "dist")

if os.path.exists(STATIC_DIR):
    assets_dir = os.path.join(STATIC_DIR, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    static_root = Path(STATIC_DIR).resolve()

    def resolve_static_path(requested_path: str) -> Path:
        candidate = (static_root / requested_path).resolve()
        if static_root == candidate or static_root in candidate.parents:
            return candidate
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    @app.get("/{fallback_path:path}")
    async def serve_frontend(fallback_path: str):
        if fallback_path == "api" or fallback_path.startswith("api/"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        # Serve favicon or other root files directly if they exist
        if fallback_path:
            safe_path = resolve_static_path(fallback_path)
            if safe_path.exists() and safe_path.is_file():
                return FileResponse(str(safe_path))
        # Otherwise fallback to index.html for React SPA routing
        index_path = static_root / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
else:
    @app.get("/")
    async def root():
        """Health check fallback when static files are missing."""
        return {
            "name": "ArchStore API",
            "version": __version__,
            "status": "running",
            "info": "Frontend static files not found. Run dev server on port 5173."
        }
