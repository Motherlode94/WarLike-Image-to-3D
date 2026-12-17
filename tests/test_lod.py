import unittest
import tempfile
from pathlib import Path
from warlike_i3d.lod import optimize,digest

class LodTests(unittest.TestCase):
    def test_bad_ratios(self):
        for ratios in ((.5,), (1,.5,.6), (1,0), (1,1)):
            with self.assertRaisesRegex(ValueError,"Ratios"):
                optimize("missing.glb","unused",ratios=ratios)

    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(ValueError,"existing GLB"):
                optimize(root/"missing.glb",root/"output")
            self.assertFalse((root/"output").exists())

    def test_digest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"master.glb"
            p.write_bytes(b"abc")
            self.assertEqual(digest(p),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
