import unittest

from scanner.security import scan_pkgbuild


class ScannerScoringTests(unittest.TestCase):
    def test_duplicate_rules_and_check_comment(self):
        content = "# check() { true; }\nmakedepends=('git')\n"
        content += "sha256sums=('abc')\n" + "curl https://example.org/archive\n" * 25
        result = scan_pkgbuild("demo", content)
        descriptions = [finding.description for finding in result.findings]
        self.assertEqual(result.risk_score, 5)
        self.assertEqual(descriptions.count("Network request using curl"), 1)
        self.assertIn("No check() function defined (testing not enforced)", descriptions)
        self.assertNotIn("Runtime dependencies declared", descriptions)
