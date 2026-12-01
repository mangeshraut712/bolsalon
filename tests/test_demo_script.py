import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DemoScriptMatchesPage(unittest.TestCase):
    """scripts/browser_demo.py drives the real page, so its labels must exist in it."""

    def test_roles_named_by_the_walkthrough_exist_in_the_page(self):
        script = (ROOT / "scripts" / "browser_demo.py").read_text(encoding="utf-8")
        page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        named = re.findall(r'get_by_role\("(heading|button)", name="([^"]+)"', script)
        self.assertTrue(named)
        for role, name in named:
            with self.subTest(role=role, name=name):
                self.assertIn(name, page)


if __name__ == "__main__":
    unittest.main()
