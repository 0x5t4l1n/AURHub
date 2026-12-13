import unittest
from unittest.mock import AsyncMock, patch

import httpx

import main
from api.routes import native


class RequestGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_write_access_requires_browser_token_and_json(self):
        with (
            patch.object(native, "CONTAINER_MODE", False),
            patch.object(main.app.state, "write_token", "test-token", create=True),
            patch.object(main.db, "clear_cache", new_callable=AsyncMock) as clear,
        ):
            async with httpx.AsyncClient(
                base_url="http://localhost", transport=httpx.ASGITransport(app=main.app)
            ) as client:
                response = await client.get("/api/write-token")
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertEqual(response.json()["token"], "test-token")
                rejected = await client.post("/api/cache/clear", json={})
                self.assertEqual(rejected.status_code, 403)
                clear.assert_not_awaited()
                allowed = await client.post(
                    "/api/cache/clear", json={}, headers={"X-AURHub-Token": "test-token"}
                )
                self.assertEqual(allowed.status_code, 200)
                clear.assert_awaited_once()
