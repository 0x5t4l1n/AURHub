"""
AUR RPC API service for ArchStore.
Handles all interactions with the Arch User Repository via the official RPC API
and yay for installations.
"""

from urllib.parse import quote

import asyncio
from contextlib import asynccontextmanager
import httpx
from container_mode import CONTAINER_MODE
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


async def _run_command(cmd: list[str], timeout: int = 30) -> tuple[str, str, int]:
    """Run a shell command safely."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            read_output(proc, cmd), timeout=None if streams_output(cmd) else timeout
        )
        return (
            stdout.decode("utf-8", errors="replace"),
            stderr.decode("utf-8", errors="replace"),
            proc.returncode,
        )
    except asyncio.TimeoutError:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.communicate()
        return "", "Command timed out", -1
    except Exception as e:
        return "", str(e), -1


class AURSearchRejected(ValueError):
    """The AUR RPC did not accept the requested search term."""


async def search_packages(query: str) -> list[dict]:
    """Search AUR packages using a query validated by the package service."""

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            response = await client.get(
                f"{AUR_RPC_BASE}/search/{quote(query, safe="")}",
                params={"by": "name-desc"},
            )
            response.raise_for_status()
            data = response.json()

            if data.get("type") == "error":
                raise AURSearchRejected(data.get("error") or "AUR rejected this query.")
            if data.get("type") != "search":
                if len(query) < 2:
                    return []
                raise RuntimeError(data.get("error") or "AUR search returned an unexpected result")

            packages = []
            for pkg in data.get("results", []):
                packages.append(_normalize_aur_package(pkg))

            # Sort by popularity descending
            packages.sort(key=lambda p: p.get("popularity", 0), reverse=True)
            packages = packages[:100]
            if packages and not CONTAINER_MODE:
                installed = {package["name"] for package in await pacman_service.list_installed()}
                for package in packages:
                    package["installed"] = package["name"] in installed
            return packages

        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError("AUR search request failed") from exc

        packages = []
        for pkg in data.get("results", []):
            packages.append(_normalize_aur_package(pkg))

        # Sort by popularity descending
        packages.sort(key=lambda p: p.get("popularity", 0), reverse=True)
        return packages[:100]  # Limit results

    except (httpx.HTTPError, Exception):
        return []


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
    helper = resolve_helper(await load_settings())
    if helper is None:
        return {"success": False, "message": "Install yay or paru to build an AUR package.", "package": name}
    stdout, stderr, code = await _run_command(
        [helper, "-S", "--noconfirm", "--", name], timeout=600
    )
    return {
        "success": False,
        "message": (
            f"Review the PKGBUILD and install {name} interactively in a terminal with "
            "yay or paru. AURHub does not run unattended AUR builds."
        ),
        "package": name,
    }


async def check_updates() -> list[dict]:
    """Check for AUR package updates."""
    settings = await load_settings()
    helper = resolve_helper(settings) if settings.check_aur else None
    if helper is None:
        return []
    stdout, _, code = await _run_command(
        [helper, "-Qua"], timeout=30
    )
    # Like pacman -Qu, the helper can return 1 with no output when there are no updates.
    if code == 1 and not stdout.strip() and not stderr.strip():
        return []
    if code != 0:
        raise RuntimeError(stderr.strip() or f"yay exited with status {code}")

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


async def get_package_file(name: str, path: str) -> Optional[str]:
    """Fetch a bounded text file from the AUR repository."""
    name = sanitize_package_name(name)

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            # The cgit branch is the PackageBase, which differs from the name
            # for split packages (e.g. foo-bin is built from base foo).
            info = await client.get(f"{AUR_RPC_BASE}/info", params={"arg[]": name})
            info.raise_for_status()
            results = info.json().get("results", [])
            if not results:
                return None
            branch = results[0].get("PackageBase") or name

            url = "https://aur.archlinux.org/cgit/aur.git/plain/PKGBUILD"
            async with client.stream("GET", url, params={"h": branch}) as response:
                if response.status_code != 200:
                    return None
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=16384):
                    content.extend(chunk)
                    if len(content) > 1024 * 1024:
                        raise ValueError("PKGBUILD exceeds the scan size limit")
                return content.decode("utf-8", errors="replace")
        except (httpx.HTTPError, ValueError):
            # ValueError covers JSON decode errors from the RPC info response.
            return None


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
