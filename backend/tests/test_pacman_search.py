import unittest

from services.pacman_service import _parse_search_results


class PacmanSearchTests(unittest.TestCase):
    def test_grouped_packages_and_installed_markers(self):
        output = (
            "extra/demo 2.0-1 (group-one group-two) [installed: 1.0-1]\n"
            "    Example package\n"
            "extra/other 1.0-1 (group-one)\n"
            "    Another package\n"
            "core/plain 1.0-1 [installed]\n"
        )
        results = _parse_search_results(output)
        self.assertEqual([item["name"] for item in results], ["demo", "other", "plain"])
        self.assertEqual([item["installed"] for item in results], [True, False, True])
        self.assertEqual(results[0]["description"], "Example package")
