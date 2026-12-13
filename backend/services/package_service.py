"""
Unified package service for ArchStore.
Merges pacman and AUR results, handles deduplication and ranking.
"""

import asyncio
import httpx
from typing import Optional
from services import arch_catalog, pacman_service, aur_service
from container_mode import CONTAINER_MODE
from database.db import db
from utils.sanitize import sanitize_search_query, sanitize_package_name, validate_source_filter


# Category definitions — maps friendly names to pacman groups
CATEGORIES = {
    "Development": {
        "icon": "code",
        "description": "Programming tools, compilers, and IDEs",
        "groups": ["base-devel"],
        "keywords": ["gcc", "git", "python", "nodejs", "rust", "go", "vim", "neovim", "code"],
    },
    "System": {
        "icon": "monitor",
        "description": "Core system utilities and tools",
        "groups": ["base", "sys-utils"],
        "keywords": ["systemd", "linux", "grub", "filesystem", "coreutils"],
    },
    "Network": {
        "icon": "wifi",
        "description": "Networking tools, browsers, and servers",
        "groups": ["network"],
        "keywords": ["firefox", "chromium", "curl", "wget", "nginx", "openssh"],
    },
    "Multimedia": {
        "icon": "music",
        "description": "Audio, video, and image tools",
        "groups": ["multimedia"],
        "keywords": ["vlc", "mpv", "ffmpeg", "gimp", "audacity", "obs"],
    },
    "Games": {
        "icon": "gamepad-2",
        "description": "Games and gaming tools",
        "groups": ["games"],
        "keywords": ["steam", "lutris", "wine", "gamemode"],
    },
    "Desktop": {
        "icon": "layout-dashboard",
        "description": "Desktop environments and window managers",
        "groups": ["gnome", "kde-applications", "xfce4"],
        "keywords": ["gnome", "kde", "xfce", "i3", "sway", "hyprland"],
    },
    "Fonts": {
        "icon": "type",
        "description": "Fonts and typography",
        "groups": ["fonts"],
        "keywords": ["ttf-dejavu", "ttf-liberation", "noto-fonts", "noto-fonts-emoji"],
    },
    "Security": {
        "icon": "shield",
        "description": "Security and privacy tools",
        "groups": [],
        "keywords": ["nftables", "gnupg", "openssl", "wireguard-tools", "tor"],
    },
}


async def search_packages(query: str, source: str = "all", *, warnings: list[str] | None = None) -> list[dict]:
    """
    Search packages from pacman, AUR, or both.
    Results are deduplicated, merged, and ranked.
    """
    query = sanitize_search_query(query)
    source = validate_source_filter(source)

    # Check cache first
    cached = await db.get_cached_search(query, source)
    if cached is not None:
        return cached

    source_failed = False
    results = []

    official = arch_catalog if CONTAINER_MODE else pacman_service

    # Run both searches concurrently
    if source == "all":
        pacman_results, aur_results = await asyncio.gather(
            official.search_packages(query),
            aur_service.search_packages(query),
            return_exceptions=True,
        )
        if isinstance(pacman_results, Exception) and isinstance(aur_results, Exception):
            raise RuntimeError("Both package search providers failed") from pacman_results
        if isinstance(pacman_results, Exception):
            source_failed = True
            pacman_results = []
        if isinstance(aur_results, Exception):
            if warnings is not None:
                warnings.append(str(aur_results))
            source_failed = True
            aur_results = []
        results = _merge_results(pacman_results, aur_results)
    elif source == "pacman":
        results = await official.search_packages(query)
    elif source == "aur":
        results = await aur_service.search_packages(query)

    # Avoid caching partial results after an upstream failure.
    if not source_failed:
        await db.set_cached_search(query, source, results)

    return results


async def get_package_info(name: str) -> Optional[dict]:
    """Get detailed package info, trying pacman first then AUR."""
    name = sanitize_package_name(name)

    # Check cache
    cached = await db.get_cached_package(name)
    if cached:
        return cached

    if CONTAINER_MODE:
        try:
            info = await arch_catalog.get_package_info(name)
        except httpx.HTTPError:
            info = await aur_service.get_package_info(name)
            if not info:
                raise
    else:
        info = await pacman_service.get_package_info(name)
    if not info:
        # Try AUR
        info = await aur_service.get_package_info(name)
    if not info and not CONTAINER_MODE:
        # Check if installed locally
        info = await pacman_service.get_installed_info(name)

    if info:
        await db.set_cached_package(name, info)

    return info


async def install_package(name: str) -> dict:
    """Install a package, auto-detecting source."""
    name = sanitize_package_name(name)

    # Try pacman first
    info = await pacman_service.get_package_info(name)
    if info:
        result = await pacman_service.install_package(name)
    else:
        result = await aur_service.install_package(name)
    if result["success"]:
        await db.clear_cache()
    return result


PROTECTED_PACKAGES = frozenset({
    "base", "glibc", "systemd", "linux", "linux-lts", "linux-zen", "linux-hardened",
    "pacman", "sudo", "polkit", "networkmanager", "python", "python-fastapi",
    "python-httpx", "python-aiosqlite", "python-pydantic", "uvicorn", "xdg-utils",
    "archstore", "archstore-git",
})


async def remove_package(name: str) -> dict:
    """Remove an installed package."""
    name = sanitize_package_name(name)
    result = await pacman_service.remove_package(name)
    if result["success"]:
        await db.clear_cache()
    return result


async def list_installed() -> list[dict]:
    """List all installed packages."""
    return await pacman_service.list_installed()


async def check_updates() -> list[dict]:
    """Check for all available updates (pacman + AUR)."""
    pacman_updates, aur_updates = await asyncio.gather(
        pacman_service.check_updates(),
        aur_service.check_updates(),
        return_exceptions=True,
    )
    if isinstance(pacman_updates, Exception):
        pacman_updates = []
    if isinstance(aur_updates, Exception):
        aur_updates = []

    return pacman_updates + aur_updates


async def get_categories() -> list[dict]:
    """Get list of package categories."""
    return [
        {"name": name, **data}
        for name, data in CATEGORIES.items()
    ]


async def get_category_packages(category: str) -> list[dict]:
    """Browse official groups and curated exact package names."""
    cat = CATEGORIES.get(category)
    if not cat:
        return []

    cached = await db.get_cached_search(category, "category")
    if cached is not None:
        return cached

    group_names = []
    if not CONTAINER_MODE:
        groups = await asyncio.gather(*(pacman_service.get_group_packages(group) for group in cat["groups"]))
        group_names = [package["name"] for group in groups for package in group]

    names = list(dict.fromkeys([*cat["keywords"], *group_names]))[:50]
    official = arch_catalog if CONTAINER_MODE else pacman_service
    slots = asyncio.Semaphore(8)

    async def fetch(name: str):
        async with slots:
            return await official.get_package_info(name)

    results = await asyncio.gather(*(fetch(name) for name in names))
    packages = [package for package in results if package is not None]
    await db.set_cached_search(category, "category", packages)
    return packages


def _merge_results(pacman: list[dict], aur: list[dict]) -> list[dict]:
    """Merge and deduplicate pacman + AUR results."""
    seen = {}

    # Pacman results take priority
    for pkg in pacman:
        seen[pkg["name"]] = pkg

    # Add AUR results if not already from pacman
    for pkg in aur:
        if pkg["name"] not in seen:
            seen[pkg["name"]] = pkg

    # Sort: installed first, then by name
    results = list(seen.values())
    results.sort(key=lambda p: (not p.get("installed", False), p.get("name", "")))

    return results
