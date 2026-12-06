"""Read-only access to the official Arch Linux package catalog."""

import httpx

CATALOG_URL = "https://archlinux.org/packages/search/json/"
REPOSITORIES = ("core", "extra", "multilib")


async def _fetch(filters: dict[str, str]) -> list[dict]:
    params = [
        *filters.items(),
        ("arch", "x86_64"),
        ("arch", "any"),
        *(("repo", repo.title()) for repo in REPOSITORIES),
        ("limit", "100"),
    ]
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(CATALOG_URL, params=params)
        response.raise_for_status()
    return response.json()["results"]


def _normalize(package: dict) -> dict:
    epoch = f'{package["epoch"]}:' if package.get("epoch") else ""
    return {
        "name": package["pkgname"],
        "version": f'{epoch}{package["pkgver"]}-{package["pkgrel"]}',
        "description": package["pkgdesc"],
        "repository": package["repo"],
        "source": "pacman",
        "installed": False,
        "arch": package["arch"],
        "url": package["url"],
        "licenses": package["licenses"],
        "groups": package["groups"],
        "depends": package["depends"],
        "opt_depends": package["optdepends"],
        "make_depends": package["makedepends"],
        "provides": package["provides"],
        "conflicts": package["conflicts"],
        "replaces": package["replaces"],
        "packager": package["packager"],
        "build_date": package["build_date"],
    }


async def search_packages(query: str) -> list[dict]:
    packages = await _fetch({"q": query})
    return [_normalize(package) for package in packages]


async def get_package_info(name: str) -> dict | None:
    packages = await _fetch({"name": name})
    for repo in REPOSITORIES:
        for package in packages:
            if package["repo"] == repo and package["pkgname"] == name:
                return _normalize(package)
    return None
