"""Regression test: PKGBUILD lookup uses the AUR PackageBase, not the package name."""

import unittest
from contextlib import asynccontextmanager
from unittest.mock import patch

from services import aur_service


class _Response:
    def __init__(self, status_code=200, body=b"", data=None):
        self.status_code = status_code
        self._body = body
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data

    async def aiter_bytes(self, chunk_size=None):
        yield self._body


class _FakeAURClient:
    """Serves the RPC info record for split package foo-bin (base foo) and cgit by branch."""

    requested_branches = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, params=None):
        return _Response(data={"results": [{"Name": "foo-bin", "PackageBase": "foo"}]})

    @asynccontextmanager
    async def stream(self, method, url, params=None):
        branch = params["h"]
        _FakeAURClient.requested_branches.append(branch)
        if branch == "foo":
            yield _Response(body=b"pkgbase=foo\n")
        else:
            yield _Response(status_code=404)


class GetPkgbuildSplitPackageTests(unittest.IsolatedAsyncioTestCase):
    async def test_split_package_fetches_pkgbuild_by_package_base(self):
        """foo-bin is fetched from the foo branch (its PackageBase), not from foo-bin."""
        _FakeAURClient.requested_branches = []
        with patch("services.aur_service.httpx.AsyncClient", _FakeAURClient):
            result = await aur_service.get_pkgbuild("foo-bin")

        self.assertEqual(result, "pkgbase=foo\n")
        self.assertEqual(_FakeAURClient.requested_branches, ["foo"])


if __name__ == "__main__":
    unittest.main()
