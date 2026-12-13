"""Regression tests for unknown /api/... routes when frontend static files exist."""

import importlib
import os
import sys
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx


class ApiFallbackTests(IsolatedAsyncioTestCase):
    async def test_unknown_api_routes_return_json_404_instead_of_index_html(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dist_dir = Path(tmpdir) / "frontend" / "dist"
            dist_dir.mkdir(parents=True)
            (dist_dir / "index.html").write_text("<html><body>SPA</body></html>", encoding="utf-8")

            backend_dir = str(Path(__file__).resolve().parents[1])
            if backend_dir not in sys.path:
                sys.path.insert(0, backend_dir)

            orig_join = os.path.join
            orig_exists = os.path.exists

            def fake_join(*parts):
                if parts[-2:] == ("frontend", "dist"):
                    return str(dist_dir)
                return orig_join(*parts)

            def fake_exists(path):
                if path == "/usr/share/archstore/frontend":
                    return False
                return orig_exists(path)

            with patch("os.path.join", side_effect=fake_join), patch("os.path.exists", side_effect=fake_exists):
                import main as main_mod

                main_mod = importlib.reload(main_mod)

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=main_mod.app),
                base_url="http://localhost",
            ) as client:
                res_unknown_api = await client.get("/api/package/git")
                self.assertEqual(res_unknown_api.status_code, 404)
                self.assertEqual(res_unknown_api.json(), {"detail": "Not found"})

                res_api_root = await client.get("/api")
                self.assertEqual(res_api_root.status_code, 404)
                self.assertEqual(res_api_root.json(), {"detail": "Not found"})

                res_health = await client.get("/api/health")
                self.assertEqual(res_health.status_code, 503)
                self.assertEqual(res_health.json()["status"], "degraded")

                res_spa = await client.get("/packages/git")
                self.assertEqual(res_spa.status_code, 200)
                self.assertIn("SPA", res_spa.text)
