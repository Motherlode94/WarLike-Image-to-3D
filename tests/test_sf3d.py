import unittest
from support import png
import tempfile
from pathlib import Path
from warlike_i3d.sf3d import generate

class StableFast3DTests(unittest.TestCase):
    def test_license_required(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaisesRegex(ValueError,"License"):
                generate(p/"input.png",p/"output",p,p)
            self.assertFalse((p/"output").exists())

    def test_missing_weights(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            image=p/"input.png"
            image.write_bytes(png())
            with self.assertRaisesRegex(ValueError,"model files"):
                generate(image,p/"output",p,p,accept_license=True)
            self.assertFalse((p/"output").exists())
