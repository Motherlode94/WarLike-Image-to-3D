import unittest
from warlike_i3d.rigging import bind

class RigTests(unittest.TestCase):
    def test_missing_source(self):
        with self.assertRaisesRegex(ValueError,"separate existing"):
            bind("missing.glb","template.glb","unused")

    def test_same_source_and_template(self):
        with self.assertRaisesRegex(ValueError,"separate existing"):
            bind("same.glb","same.glb","unused")
