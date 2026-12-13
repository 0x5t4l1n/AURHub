"""Container API regression tests with mocked upstream catalogs."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

import main
from api.routes import native
from database.db import db
from services import aur_service, package_service


class ContainerTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        database = Path(self.enterContext(TemporaryDirectory())) / "archstore.db"
        self.enterContext(patch.object(db, "db_path", str(database)))
        for module in (main, native, aur_service, package_service):
            self.enterContext(patch.object(module, "CONTAINER_MODE", True))
        self.enterContext(
            patch.object(asyncio, "create_subprocess_exec", side_effect=AssertionError("host command"))
        )

        async_client = httpx.AsyncClient
        self.requests = []

        def upstream(request):
            self.requests.append(request)
            if request.url.host == "archlinux.org":
                query = request.url.params
                self.assertEqual(query.get_list("repo"), ["Core", "Extra", "Multilib"])
                self.assertEqual(query.get_list("arch"), ["x86_64", "any"])
                package = {
                    "pkgname": "git", "pkgver": "2.54", "pkgrel": "1", "epoch": 1,
                    "pkgdesc": "Version control", "repo": "extra", "arch": "x86_64",
                    "url": "https://git-scm.com", "licenses": ["GPL-2.0-only"],
                    "groups": [], "depends": ["glibc"], "optdepends": [],
                    "makedepends": [], "provides": [], "conflicts": [], "replaces": [],
                    "packager": "Arch Linux", "build_date": "2026-01-01",
                }
                name = query.get("name")
                return httpx.Response(200, json={"valid": True, "results": [package] if name in (None, "git") else []})
            self.assertEqual(request.url.host, "aur.archlinux.org")
            if request.url.path.endswith("/PKGBUILD"):
                self.assertEqual(request.url.params.get("h"), "widget")
                return httpx.Response(200, text="pkgname=widget\nsudo -n true\nsha256sums=('SKIP')\n")
            return httpx.Response(200, json={
                "type": "search",
                "results": [{"Name": "widget", "Description": "Demo", "Version": "1-1"}],
            })

        def mocked_client(**kwargs):
            return async_client(transport=httpx.MockTransport(upstream), **kwargs)

        self.enterContext(patch.object(httpx, "AsyncClient", side_effect=mocked_client))
        await self.enterAsyncContext(main.lifespan(main.app))
        self.client = await self.enterAsyncContext(
            async_client(transport=httpx.ASGITransport(app=main.app), base_url="http://localhost")
        )

    async def test_host_operations_are_forbidden(self):
        self.assertEqual((await self.client.get("/api/health")).json()["mode"], "container")
        for method, path in (
            ("POST", "/api/packages/git/install"),
            ("POST", "/api/packages/git/remove"),
            ("GET", "/api/packages/installed"),
            ("GET", "/api/updates/check"),
            ("POST", "/api/updates/apply"),
            ("GET", "/api/write-token"),
            ("POST", "/api/cache/clear"),
        ):
            with self.subTest(path=path):
                self.assertEqual((await self.client.request(method, path)).status_code, 403)
        self.assertEqual(self.requests, [])

    async def test_search_metadata_categories_and_cache(self):
        path = "/api/packages/search?q=widget&source=aur"
        result = (await self.client.get(path)).json()
        self.assertEqual(result["results"][0]["name"], "widget")
        self.assertEqual((await self.client.get(path)).json(), result)
        self.assertEqual(len(self.requests), 1)
        official = (await self.client.get("/api/packages/search?q=git&source=pacman")).json()
        self.assertEqual(official["results"][0]["version"], "1:2.54-1")
        self.assertEqual((await self.client.get("/api/packages/git")).json()["depends"], ["glibc"])
        self.assertFalse((await self.client.get("/api/packages/widget")).json()["installed"])
        self.assertGreater((await self.client.get("/api/categories")).json()["count"], 0)
        self.assertGreater((await self.client.get("/api/categories/Development")).json()["count"], 0)

    async def test_scanner_treats_pkgbuild_as_text(self):
        result = (await self.client.get("/api/packages/widget/scan")).json()
        self.assertTrue(result["scanned"])
        self.assertGreater(result["risk_score"], 0)
