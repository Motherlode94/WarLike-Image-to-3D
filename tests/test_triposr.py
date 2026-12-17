import unittest
import tempfile
from pathlib import Path
from warlike_i3d.triposr import validate_glb, generate

class TripoSRTests(unittest.TestCase):
    def test_invalid_glb(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"mesh.glb"
            p.write_bytes(b"not a mesh")
            with self.assertRaises(ValueError):
                validate_glb(p)

    def test_missing_image_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            with self.assertRaises(ValueError):
                generate(p/"missing.png", p/"output", p, p)
            self.assertFalse((p/"output").exists())
