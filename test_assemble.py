import tempfile
import unittest
from pathlib import Path

import assemble


class Assemble(unittest.TestCase):
    def test_every_site_is_published_at_its_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "_site"
            assemble.assemble(out)
            self.assertIn("<title>AI Khabar</title>", (out / "index.html").read_text(encoding="utf-8"))
            self.assertTrue((out / "data/news.json").is_file())
            self.assertIn("<title>My money rules</title>", (out / "money/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
