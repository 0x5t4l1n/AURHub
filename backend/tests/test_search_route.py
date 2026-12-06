"""Regression tests for the search route's query handling.

The real package service runs; only the cache and upstream sources are mocked.
"""

import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from api.routes import packages
from services import package_service


class SearchRouteQueryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        """Replace cache and package sources with isolated async mocks."""
        self.db = patch.object(package_service, "db").start()
        self.db.get_cached_search = AsyncMock(return_value=None)
        self.db.set_cached_search = AsyncMock()
        official_source = package_service.arch_catalog if package_service.CONTAINER_MODE else package_service.pacman_service
        self.official = patch.object(
            official_source, "search_packages", new_callable=AsyncMock
        ).start()
        self.official.return_value = []
        self.aur = patch.object(
            package_service.aur_service, "search_packages", new_callable=AsyncMock
        ).start()
        self.aur.return_value = []
        self.addCleanup(patch.stopall)

    async def test_query_with_shell_characters_is_rejected_with_400(self):
        """Invalid characters are rejected, not silently removed, and nothing is searched."""
        with self.assertRaises(HTTPException) as ctx:
            await packages.search_packages(q="c++ (gcc)", source="all")

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("'('", ctx.exception.detail)
        self.official.assert_not_called()
        self.aur.assert_not_called()
        self.db.set_cached_search.assert_not_called()

    async def test_query_that_is_empty_after_trimming_is_rejected(self):
        """Whitespace-only queries are rejected before cache or upstream access."""
        with self.assertRaises(HTTPException) as ctx:
            await packages.search_packages(q="   ", source="all")

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.detail, "Search query cannot be empty")
        self.db.get_cached_search.assert_not_called()
        self.official.assert_not_called()
        self.aur.assert_not_called()
        self.db.set_cached_search.assert_not_called()

    async def test_valid_query_is_searched_cached_and_echoed_unchanged(self):
        """The service searches and caches the query the user typed; the response echoes it."""
        response = await packages.search_packages(q="git", source="all")

        self.assertEqual(response["query"], "git")
        self.official.assert_awaited_once_with("git")
        self.aur.assert_awaited_once_with("git")
        self.db.get_cached_search.assert_awaited_once_with("git", "all")
        self.db.set_cached_search.assert_awaited_once_with("git", "all", [])


if __name__ == "__main__":
    unittest.main()
