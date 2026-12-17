import tempfile
import unittest
from pathlib import Path
from support import jpeg_header, png, webp_header
from warlike_i3d.images import MAX_BYTES, check_image, check_image_file, probe

class ImageTests(unittest.TestCase):
    def test_dimensions_are_read_from_each_format(self):
        self.assertEqual(probe(png(5, 3)), ("png", 5, 3))
        self.assertEqual(probe(jpeg_header(640, 480)), ("jpeg", 640, 480))
        self.assertEqual(probe(webp_header(300, 200)), ("webp", 300, 200))

    def test_content_must_match_extension(self):
        self.assertEqual(check_image(png(), ".PNG"), {"format": "png", "width": 2, "height": 2})
        self.assertEqual(check_image(jpeg_header(8, 8), ".jpg")["format"], "jpeg")
        self.assertEqual(check_image(jpeg_header(8, 8), ".jpeg")["format"], "jpeg")
        with self.assertRaisesRegex(ValueError, "does not match"):
            check_image(png(), ".jpg")
        with self.assertRaisesRegex(ValueError, "Not a PNG"):
            check_image(b"#!/bin/sh\necho not an image\n", ".png")
        with self.assertRaisesRegex(ValueError, "Expected local PNG"):
            check_image(png(), ".gif")

    def test_budgets(self):
        self.assertEqual(check_image(jpeg_header(4000, 4000), ".jpg")["width"], 4000)
        with self.assertRaisesRegex(ValueError, "pixel budget"):
            check_image(jpeg_header(4001, 4000), ".jpg")
        with self.assertRaisesRegex(ValueError, "pixel budget"):
            check_image(webp_header(16384, 16384), ".webp")
        with self.assertRaisesRegex(ValueError, "20 MiB"):
            check_image(png() + b"\x00" * MAX_BYTES, ".png")
        with self.assertRaisesRegex(ValueError, "no pixels"):
            check_image(jpeg_header(0, 10), ".jpg")

    def test_truncated_headers_are_refused(self):
        for data in (png()[:20], jpeg_header(10, 10)[:22], webp_header(10, 10)[:20], b"\xff\xd8\xff\xda\x00\x02"):
            with self.assertRaises(ValueError):
                probe(data)

    def test_file_check(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "ok.png").write_bytes(png(7, 9))
            (root / "fake.png").write_bytes(b"fixture")
            self.assertEqual(check_image_file(root / "ok.png")["height"], 9)
            with self.assertRaisesRegex(ValueError, "Not a PNG"):
                check_image_file(root / "fake.png")
            with self.assertRaisesRegex(ValueError, "Expected local PNG"):
                check_image_file(root / "missing.png")
