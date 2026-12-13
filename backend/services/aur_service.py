"""
AUR RPC API service for ArchStore.
Handles all interactions with the Arch User Repository via the official RPC API
and yay for installations.
"""

from urllib.parse import quote

from contextlib import asynccontextmanager
import httpx
from container_mode import CONTAINER_MODE
from services import pacman_service
from utils.subprocesses import run_command as _run_command
from services.helper_settings import load_settings, resolve_helper
from typing import Optional
from utils.sanitize import sanitize_package_name

AUR_RPC_BASE = "https://aur.archlinux.org/rpc/v5"
AUR_PACKAGE_URL = "https://aur.archlinux.org/packages"


_client: Optional[httpx.AsyncClient] = None


@asynccontextmanager
async def lifespan():
    """Reuse upstream connections for the lifetime of the API."""
    global _client
    async with httpx.AsyncClient(headers={"User-Agent": "AURHub (+https://github.com/0x5t4l1n/AURHub)"}) as client:
        _client = client
        try:
            yield
        finally:
            _client = None


def get_client() -> httpx.AsyncClient:
    if _client is None:
        raise RuntimeError("AUR client is not initialized")
    return _client


class AURSearchRejected(ValueError):
    """The AUR RPC did not accept the requested search term."""


async def search_packages(query: str) -> list[dict]:
    """Search AUR packages using a query validated by the package service."""
    if len(query) < 2:
        raise AURSearchRejected("AUR searches require at least two characters.")
    try:
        response = await get_client().get(
            f"{AUR_RPC_BASE}/search/{quote(query, safe='')}",
            params={"by": "name-desc"},
        )
        data = response.json()
        if data.get("type") == "error":
            raise AURSearchRejected(data.get("error") or "AUR rejected this query.")
        response.raise_for_status()
        if data.get("type") != "search":
            raise RuntimeError("Unexpected AUR search response")
    except (httpx.HTTPError, ValueError) as exc:
        if isinstance(exc, AURSearchRejected):
            raise
        raise RuntimeError("AUR search request failed") from exc

    packages = [_normalize_aur_package(pkg) for pkg in data.get("results", [])]
    packages.sort(key=lambda pkg: pkg["popularity"], reverse=True)
    packages = packages[:100]
    if packages and not CONTAINER_MODE:
        installed = {pkg["name"] for pkg in await pacman_service.list_installed()}
        for pkg in packages:
            pkg["installed"] = pkg["name"] in installed
    return packages


async def get_package_info(name: str) -> Optional[dict]:
    """Get detailed info about an AUR package."""
    name = sanitize_package_name(name)

    client = get_client()
    try:
        response = await client.get(
            f"{AUR_RPC_BASE}/info",
            timeout=10,
            params={"arg[]": name},
        )
        response.raise_for_status()
        data = response.json()

        results = data.get("results", [])
        if not results:
            return None

        pkg = _normalize_aur_package(results[0])

        # Check if installed
        if not CONTAINER_MODE:
            _, _, code = await _run_command(["pacman", "-Q", name], timeout=5)
            pkg["installed"] = code == 0

        return pkg

    except (httpx.HTTPError, Exception):
        return None


async def install_package(name: str) -> dict:
    """Require a terminal review before building third-party packages."""
    name = sanitize_package_name(name)
    helper = resolve_helper(await load_settings()) or "yay or paru"
    return {
        "success": False,
        "message": (
            f"Review the PKGBUILD and install {name} interactively in a terminal with "
            f"{helper}. AURHub does not run unattended AUR builds."
        ),
        "package": name,
    }


async def check_updates() -> list[dict]:
    """Check for AUR package updates."""
    settings = await load_settings()
    helper = resolve_helper(settings) if settings.check_aur else None
    if helper is None:
        return []
    stdout, stderr, code = await _run_command(
        [helper, "-Qua"], timeout=30
    )
    # Like pacman -Qu, the helper can return 1 with no output when there are no updates.
    if code == 1 and not stdout.strip() and not stderr.strip():
        return []
    if code != 0:
        raise RuntimeError(stderr.strip() or f"{helper} exited with status {code}")

    updates = []
    for line in stdout.strip().split("\n"):
        if line.strip():
            parts = line.split()
            if len(parts) >= 4:
                updates.append({
                    "name": parts[0],
                    "current_version": parts[1],
                    "new_version": parts[3],
                    "source": "aur",
                })
    return updates


async def get_pkgbuild(name: str) -> Optional[str]:
    return await get_package_file(name, "PKGBUILD")


@asynccontextmanager
async def _file_client():
    if _client is not None:
        yield _client
    else:
        async with httpx.AsyncClient(timeout=15) as client:
            yield client


async def get_package_file(name: str, path: str) -> Optional[str]:
    """Fetch a bounded text file from the package base."""
    name = sanitize_package_name(name)
    try:
        async with _file_client() as client:
            info = await client.get(f"{AUR_RPC_BASE}/info", params={"arg[]": name})
            info.raise_for_status()
            try:
                payload = info.json()
            except ValueError as exc:
                raise ConnectionError("AUR returned an invalid package lookup response") from exc
            if not isinstance(payload, dict) or payload.get("type") == "error":
                raise ConnectionError("AUR could not complete the package lookup")
            results = payload.get("results")
            if not isinstance(results, list) or (results and not isinstance(results[0], dict)):
                raise ConnectionError("AUR returned an invalid package lookup response")
            if not results:
                return None
            branch = results[0].get("PackageBase") or name
            url = "https://aur.archlinux.org/cgit/aur.git/plain/" + quote(path, safe="/")
            async with client.stream("GET", url, params={"h": branch}) as response:
                if response.status_code == 404:
                    return None
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=16384):
                    content.extend(chunk)
                    if len(content) > 1024 * 1024:
                        raise ValueError("AUR file exceeds the scan size limit")
                return content.decode("utf-8", errors="replace")
    except httpx.HTTPError as exc:
        raise ConnectionError("Could not retrieve AUR package files") from exc


def _normalize_aur_package(pkg: dict) -> dict:
    """Convert AUR RPC response to our standard package format."""
    return {
        "name": pkg.get("Name", ""),
        "version": pkg.get("Version", ""),
        "description": pkg.get("Description", ""),
        "maintainer": pkg.get("Maintainer", "Orphaned"),
        "url": pkg.get("URL", ""),
        "votes": pkg.get("NumVotes", 0),
        "popularity": pkg.get("Popularity", 0),
        "out_of_date": pkg.get("OutOfDate") is not None,
        "first_submitted": pkg.get("FirstSubmitted", 0),
        "last_modified": pkg.get("LastModified", 0),
        "source": "aur",
        "repository": "aur",
        "aur_url": f"{AUR_PACKAGE_URL}/{pkg.get('Name', '')}",
        "package_base": pkg.get("PackageBase", ""),
        "installed": False,
        "depends": pkg.get("Depends") or [],
        "make_depends": pkg.get("MakeDepends") or [],
        "opt_depends": pkg.get("OptDepends") or [],
        "licenses": pkg.get("License") or [],
        "provides": pkg.get("Provides") or [],
        "conflicts": pkg.get("Conflicts") or [],
        "replaces": pkg.get("Replaces") or [],
    }
