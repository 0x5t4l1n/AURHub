"""Regression tests: package write operations must not run concurrently."""

import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI

from api.routes import packages as packages_routes
from api.routes.native import require_native


class PackageOperationLockTests(IsolatedAsyncioTestCase):
    async def test_second_write_while_first_is_running_returns_409(self):
        """A remove requested while an install is running is rejected with 409."""
        app = FastAPI()
        app.include_router(packages_routes.router)
        app.dependency_overrides[require_native] = lambda: None

        started = asyncio.Event()
        release = asyncio.Event()

        async def slow_install(name):
            started.set()
            await release.wait()
            return {"success": True, "message": "ok", "package": name}

        with patch.object(packages_routes.package_service, "install_package",
                          new=AsyncMock(side_effect=slow_install)), \
             patch.object(packages_routes.package_service, "remove_package",
                          new=AsyncMock(return_value={"success": True, "message": "ok", "package": "git"})):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                first = asyncio.create_task(client.post("/api/packages/git/install"))
                await started.wait()

                second = await client.post("/api/packages/git/remove")
                self.assertEqual(second.status_code, 409)

                release.set()
                self.assertEqual((await first).status_code, 200)
