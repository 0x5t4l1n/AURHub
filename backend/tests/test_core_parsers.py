import unittest

from scanner.security import scan_pkgbuild
from services.pacman_service import _parse_package_info, _parse_search_results
from utils.sanitize import sanitize_package_name, sanitize_search_query


class SanitizerTests(unittest.TestCase):
    def test_package_names_preserve_supported_characters(self):
        self.assertEqual(sanitize_package_name(" example-tool+addon "), "example-tool+addon")

    def test_invalid_names_and_empty_searches_are_rejected(self):
        for invalid in ("", "package/name", "two words", "a" * 257):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                sanitize_package_name(invalid)
        with self.assertRaises(ValueError):
            sanitize_search_query("  ")


class ScannerTests(unittest.TestCase):
    def test_conventional_build_metadata_has_no_risk_score(self):
        result = scan_pkgbuild("demo", "pkgname=demo\nsha256sums=('abc')\ncheck() { true; }\n")
        self.assertTrue(result.scanned)
        self.assertEqual(result.risk_score, 0)

    def test_empty_build_reports_warning(self):
        result = scan_pkgbuild("demo", "")
        self.assertTrue(result.scanned)
        self.assertEqual(result.findings[0].category, "empty")
        self.assertEqual(result.findings[0].severity, "warning")


class PacmanParserTests(unittest.TestCase):
    def test_search_retains_descriptions_and_installed_state(self):
        output = "extra/demo 2-1 [installed: 1-1]\n    Demonstration package\ncore/other 1-1\n"
        installed, other = _parse_search_results(output)
        self.assertEqual(installed["description"], "Demonstration package")
        self.assertTrue(installed["installed"])
        self.assertFalse(other["installed"])

    def test_info_parser_preserves_continued_description(self):
        output = "Name : demo\nDescription : First line\n              second line\nVersion : 1-1"
        result = _parse_package_info(output)
        self.assertEqual(result["description"], "First line second line")
        self.assertEqual(result["version"], "1-1")
