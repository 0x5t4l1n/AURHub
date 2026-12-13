"""
Package API routes for ArchStore.
Handles search, info, install, and remove endpoints.
"""

from typing import Literal

from api.models import OperationResult, Package, PackageList, ScanResult, SearchResult
from fastapi import APIRouter, Depends, HTTPException, Query
from api.routes.native import require_native
from api.request_guard import guard_package_writes
from services import package_service, aur_service, pacman_service
from services.operation_history import record_operation
from services.operation_lock import OperationBusy, exclusive_write
from scanner.security import ScanFinding, add_related_findings, related_source_paths, scan_pkgbuild
from utils.sanitize import sanitize_package_name

router = APIRouter(dependencies=[Depends(guard_package_writes)], prefix="/api/packages", tags=["packages"])


@router.get("/search", response_model=SearchResult, response_model_exclude_unset=True)
async def search_packages(
    q: str = Query(..., min_length=1, max_length=128, description="Search query"),
    source: Literal["all", "pacman", "aur"] = Query("all", description="Source filter: all, pacman, aur"),
    limit: int = 100,
    offset: int = 0,
    sort: Literal["rank", "name", "repo"] = "rank",
):
    """Search packages across pacman and AUR."""
    try:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Search limits must be between 1 and 100, with a nonnegative offset")
        warnings = []
        results = await package_service.search_packages(q, source, warnings=warnings)
        if sort == "name":
            results = sorted(results, key=lambda package: package["name"].casefold())
        elif sort == "repo":
            results = sorted(results, key=lambda package: (
                package.get("repository", "").casefold(), package["name"].casefold()
            ))
        return {"results": results[offset:offset + limit], "count": len(results), "query": q,
                "source": source, **({"warnings": warnings} if warnings else {})}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@router.get("/installed", response_model=PackageList, response_model_exclude_unset=True, dependencies=[Depends(require_native)])
async def list_installed():
    """List all installed packages."""
    try:
        packages = await package_service.list_installed()
        return {"results": packages, "count": len(packages)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list packages: {str(e)}")


@router.get("/{name}", response_model=Package, response_model_exclude_unset=True)
async def get_package_info(name: str):
    """Get detailed info about a specific package."""
    try:
        name = sanitize_package_name(name)
        info = await package_service.get_package_info(name)
        if not info:
            raise HTTPException(status_code=404, detail=f"Package '{name}' not found")
        return info
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get package info: {str(e)}")


@router.get("/{name}/scan", response_model=ScanResult, response_model_exclude_unset=True)
async def scan_package(name: str):
    """Scan an AUR package's PKGBUILD for security issues."""
    try:
        name = sanitize_package_name(name)
        pkgbuild = await aur_service.get_pkgbuild(name)
        if not pkgbuild:
            return {
                "package_name": name,
                "risk_score": 0,
                "findings": [],
                "scanned": False,
                "reason": "not_found",
                "risk_level": "unknown",
                "message": "PKGBUILD not found (may be a pacman package)",
            }
        result = scan_pkgbuild(name, pkgbuild)
        paths, skipped = related_source_paths(pkgbuild)
        for path in paths:
            content = await aur_service.get_package_file(name, path)
            if content is not None:
                add_related_findings(result, path, content)
            else:
                result.findings.append(ScanFinding(
                    severity="info",
                    category="scan_scope",
                    description=f"Could not retrieve {path} for inspection",
                ))
        if skipped:
            result.findings.append(ScanFinding(
                severity="info",
                category="scan_scope",
                description="Some remote or additional source files were outside this scan's scope",
            ))
        return result.to_dict()
    except ConnectionError:
        return {
            "package_name": name,
            "risk_score": 0,
            "findings": [],
            "scanned": False,
            "reason": "network_error",
            "risk_level": "unknown",
            "message": "Could not fetch PKGBUILD from AUR",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{name}/install", response_model=OperationResult)
async def install_package(name: str):
    """Install a package."""
    try:
        name = sanitize_package_name(name)
        async with exclusive_write():
            result = await record_operation("install", name, lambda: package_service.install_package(name))
        if not result["success"]:
            raise HTTPException(status_code=500, detail=result["message"])
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except OperationBusy as e:
        raise HTTPException(status_code=409, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Install failed: {str(e)}")


@router.post("/{name}/remove", deprecated=True)
@router.delete("/{name}")
async def remove_package(name: str, dry_run: bool = False):
    """Remove an installed package."""
    try:
        name = sanitize_package_name(name)
        if dry_run:
            return {"packages": await pacman_service.preview_removal(name)}
        async with exclusive_write():
            result = await record_operation("remove", name, lambda: package_service.remove_package(name))
        if not result["success"]:
            raise HTTPException(status_code=500, detail=result["message"])
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except OperationBusy as e:
        raise HTTPException(status_code=409, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Remove failed: {str(e)}")
