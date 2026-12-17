import unittest
from warlike_i3d.catalog import model_catalog

class FoundationTests(unittest.TestCase):
    def test_candidates_are_unique_and_disabled(self):
        models = model_catalog()
        self.assertEqual(len(models), len({m["id"] for m in models}))
        self.assertTrue(all(not m["enabled"] for m in models))

    def test_local_candidate(self):
        self.assertEqual(model_catalog()[0]["id"], "triposr")
        self.assertEqual(model_catalog()[0]["target"], "local")
