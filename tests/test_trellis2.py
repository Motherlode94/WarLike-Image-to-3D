import unittest
from support import png
import tempfile
from pathlib import Path
from warlike_i3d.trellis2 import generate

class Trellis2Tests(unittest.TestCase):
    def test_explicit_acknowledgement(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaisesRegex(ValueError,"licenses"):
                generate(p/"input.png",p/"job",p,p)
            self.assertFalse((p/"job").exists())

    def test_invalid_budget(self):
        with self.assertRaisesRegex(ValueError,"settings"):
            generate("x","y","z","w",acknowledge_dependencies=True,triangles=1000001)

    def test_missing_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            image=p/"input.png"
            image.write_bytes(png())
            with self.assertRaisesRegex(ValueError,"snapshot"):
                generate(image,p/"job",p,p,acknowledge_dependencies=True)
            self.assertFalse((p/"job").exists())
