import re
import tomllib
import unittest
from pathlib import Path
import warlike_i3d
from warlike_i3d.catalog import model_catalog

class FoundationTests(unittest.TestCase):
    def test_candidates_are_unique_and_disabled(self):
        models = model_catalog()
        self.assertEqual(len(models), len({m["id"] for m in models}))
        self.assertTrue(all(not m["enabled"] for m in models))

    def test_local_candidate(self):
        self.assertEqual(model_catalog()[0]["id"], "triposr")
        self.assertEqual(model_catalog()[0]["target"], "local")

    def test_version_is_stated_once_and_matches_readme(self):
        root = Path(__file__).resolve().parent.parent
        self.assertIn(f"Version {warlike_i3d.__version__} ", (root / "README.md").read_text(encoding="utf-8"))
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertNotIn("version", project["project"])
        self.assertEqual(project["tool"]["setuptools"]["dynamic"]["version"], {"attr": "warlike_i3d.__version__"})
        self.assertTrue(re.fullmatch(r"\d+\.\d+\.\d+(-alpha\.\d+)?", warlike_i3d.__version__))
