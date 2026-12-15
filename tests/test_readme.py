"""The README's images and local links point at files that exist."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ReadmeLinks(unittest.TestCase):
    def test_local_images_and_links_exist(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            text = f.read()
        targets = re.findall(r'src="([^"]+)"', text) + re.findall(r"\]\(([^)#\s]+)\)", text)
        local = [t for t in targets if not t.startswith(("http://", "https://", "mailto:"))]
        self.assertGreater(len(local), 10)
        missing = [t for t in local if not os.path.exists(os.path.join(ROOT, t))]
        self.assertEqual(missing, [])

    def test_figures_are_self_contained_svg(self):
        folder = os.path.join(ROOT, "docs", "readme")
        for name in os.listdir(folder):
            if name.endswith(".svg"):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    svg = f.read()
                self.assertNotIn("<script", svg, name)        # GitHub would strip it; we never need it
                self.assertNotIn("href=\"http", svg, name)     # no external fetches
                self.assertIn("prefers-reduced-motion", svg, name)


if __name__ == "__main__":
    unittest.main()
