"""Regression tests for package name validation and option injection."""

import unittest
from unittest.mock import AsyncMock, patch

from services import aur_service, pacman_service
from utils.sanitize import sanitize_package_name


class SanitizePackageNameTests(unittest.TestCase):
    def test_rejects_names_that_pacman_would_read_as_options(self):
        """A leading '-' turns the name into an option, so it is not a name."""
        for name in ("-u", "-dd", "--sysupgrade", "--noscriptlet", "-S"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    sanitize_package_name(name)

    def test_rejects_a_leading_dot(self):
        """Arch does not allow a package name to start with '.'."""
        for name in (".", ".hidden", "..", "./etc"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    sanitize_package_name(name)

    def test_accepts_real_package_names(self):
        """Names that contain '-' or '.' after the first character are unchanged."""
        for name in (
            "git",
            "base-devel",
            "python-requests",
            "lib32-glibc",
            "gtk3",
            "ffmpeg4.4",
            "@scope",
            "_internal",
            "++builder",
        ):
            with self.subTest(name=name):
                self.assertEqual(sanitize_package_name(name), name)

    def test_strips_surrounding_whitespace_before_validating(self):
        self.assertEqual(sanitize_package_name("  git  "), "git")
        with self.assertRaises(ValueError):
            sanitize_package_name("  -u  ")


class EndOfOptionsSeparatorTests(unittest.IsolatedAsyncioTestCase):
    """Every command that takes a package name puts '--' in front of it."""

    def setUp(self):
        self.pacman_run = patch.object(
            pacman_service, "_run_command", new_callable=AsyncMock, return_value=("", "", 0)
        ).start()
        self.aur_run = patch.object(
            aur_service, "_run_command", new_callable=AsyncMock, return_value=("", "", 0)
        ).start()
        self.addCleanup(patch.stopall)

    def assert_separated(self, cmd, name):
        """'--' comes after the options and immediately before the name."""
        self.assertIn("--", cmd)
        self.assertEqual(cmd[cmd.index("--") + 1], name)
        self.assertEqual(cmd[-1], name)

    async def test_pacman_install_and_remove(self):
        await pacman_service.install_package("git")
        self.assert_separated(self.pacman_run.await_args.args[0], "git")

        self.pacman_run.reset_mock()
        await pacman_service.remove_package("git")
        self.assert_separated(self.pacman_run.await_args.args[0], "git")

    async def test_pacman_is_installed(self):
        await pacman_service.is_installed("git")
        self.assert_separated(self.pacman_run.await_args.args[0], "git")

    async def test_aur_install_requires_interactive_review(self):
        with patch.object(aur_service, "load_settings", new_callable=AsyncMock), patch.object(
            aur_service, "resolve_helper", return_value="yay"
        ):
            result = await aur_service.install_package("example-package")
        self.assertFalse(result["success"])
        self.assertIn("interactively", result["message"])
        self.aur_run.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
