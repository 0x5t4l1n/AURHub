import secrets

from fastapi import Depends, HTTPException, Request

from api.routes.native import require_native


LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")
DEV_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
)


def require_local_origin(request: Request):
    origin = request.headers.get("origin")
    same_origin = f"{request.url.scheme}://{request.url.netloc}"
    if origin and origin != same_origin and origin not in DEV_ORIGINS:
        raise HTTPException(status_code=403, detail="Untrusted request origin")


def guard_package_writes(request: Request):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        require_native()
        require_write_access(request)


def require_write_access(request: Request, _: None = Depends(require_native)):
    require_local_origin(request)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=415, detail="Expected application/json")

    expected = getattr(request.app.state, "write_token", None)
    supplied = request.headers.get("x-aurhub-token", "")
    if not expected or not secrets.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=403, detail="Missing or invalid write token")
