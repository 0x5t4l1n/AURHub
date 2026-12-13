import unittest

from scanner.security import scan_pkgbuild


class SourceChecksumTests(unittest.TestCase):
    def test_skipped_archive_is_flagged_but_vcs_skip_is_allowed(self):
        content = "source=('http://example.org/code.tar.gz' 'git+https://example.org/code.git')\n"
        content += "sha256sums=('SKIP' 'SKIP')"
        result = scan_pkgbuild("demo", content)
        categories = [finding.category for finding in result.findings]
        self.assertEqual(categories.count("unverified_source"), 1)
        self.assertIn("insecure_transport", categories)
        self.assertIn("missing_verification", categories)
