import json
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from support import QUAD, TRIANGLE, jpeg_header, mesh_glb, pack_glb, png, textured_glb, webp_header
from warlike_i3d import page
from warlike_i3d.images import check_image
from warlike_i3d.materials import inspect
from warlike_i3d.triposr import validate_glb

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")

class PageTests(unittest.TestCase):
    def test_everything_is_in_one_sealed_file(self):
        self.assertEqual(page.seal(HTML), HTML, "run python scripts/seal_page.py")
        self.assertEqual((ROOT / "warlike_i3d" / "ui" / "index.html").read_text(encoding="utf-8"), HTML)
        self.assertEqual(sorted(p.name for p in (ROOT / "warlike_i3d" / "ui").iterdir()), ["index.html"])
        body, policy = page.load()
        self.assertEqual(body.decode("utf-8"), HTML)
        self.assertIn(page.policy(HTML), HTML)
        self.assertTrue(policy.startswith(page.policy(HTML)))

    def test_page_loads_nothing_and_runs_only_its_own_code(self):
        self.assertEqual(len(re.findall(r"<script\b", HTML)), 1)
        self.assertEqual(len(re.findall(r"<style\b", HTML)), 1)
        for forbidden in (r"<link\b", r"<script[^>]+src", r"<iframe\b", r"\son[a-z]+\s*=", r"\sstyle\s*=", r"https?://", r"\beval\(", r"innerHTML", r"@import", r"url\("):
            self.assertIsNone(re.search(forbidden, HTML), forbidden)
        policy = page.policy(HTML)
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("unsafe", policy)
        # The policy must come before the code it governs.
        self.assertLess(HTML.index("Content-Security-Policy"), HTML.index("<style>"))

    def test_text_to_image_is_announced_but_cannot_be_used(self):
        # Coming soon: the controls exist, are disabled, and no code refers to them.
        self.assertRegex(HTML, r'<textarea id="prompt"[^>]*\bdisabled\b')
        self.assertRegex(HTML, r'<button type="button" id="textToImage" disabled>')
        self.assertIn("rien n'est généré à partir d'un texte", HTML)
        script = re.search(r"<script>(.*?)</script>", HTML, re.S).group(1)
        self.assertNotIn("textToImage", script)
        self.assertNotIn("prompt", script)

    def test_edit_without_sealing_is_detected(self):
        edited = HTML.replace('"use strict";', '"use strict";fetch("//example.invalid");')
        self.assertNotEqual(page.seal(edited), edited)
        with self.assertRaises(ValueError):
            page.seal(HTML.replace("<style>", "<style></style><style>"))

@unittest.skipUnless(shutil.which("node"), "Node.js runs the page's checks outside a browser")
class PageAgreesWithPythonTests(unittest.TestCase):
    """The browser checks and the Python checks must give the same verdict on the same bytes."""
    def verdicts(self, files):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for name, data in files:
                paths.append(Path(d) / name)
                paths[-1].write_bytes(data)
            out = subprocess.run(["node", str(ROOT / "tests" / "page_check.mjs"), str(ROOT / "index.html"), *map(str, paths)],
                                 check=True, capture_output=True, text=True, timeout=60).stdout
            return list(zip(paths, json.loads(out)))

    def test_glb_verdicts_match(self):
        def interleaved(doc):
            doc["bufferViews"][0].update(byteStride=16, byteLength=48)
            for view in doc["bufferViews"][1:]:
                view["byteOffset"] += 12
            doc["buffers"][0]["byteLength"] += 12
        packed = b"".join(struct.pack("<3f", *p) + b"\xff" * 4 for p in TRIANGLE)
        header_only = {"meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}], "images": [{}], "textures": [{}]}
        cases = {
            "valid": textured_glb(),
            "interleaved": textured_glb(edit=interleaved, binary_edit=lambda data: packed + data[36:]),
            "no-uv": textured_glb(edit=lambda doc: doc["meshes"][0]["primitives"][0]["attributes"].update(NORMAL=0)),
            "header-only": pack_glb(header_only),
            "no-accessors": pack_glb({**header_only, "buffers": [{"byteLength": 4}]}, b"\x00" * 4),
            "outside": textured_glb(edit=lambda doc: doc["accessors"][0].update(count=4000)),
            "empty": textured_glb(edit=lambda doc: doc["accessors"][0].update(count=0)),
            "wrong-type": textured_glb(edit=lambda doc: doc["accessors"][0].update(componentType=5123)),
            "compressed": textured_glb(edit=lambda doc: doc["accessors"][0].pop("bufferView")),
            "nan": textured_glb(((0, 0, 0), (float("nan"), 0, 0), (0, 1, 0))),
            "inf": textured_glb(((0, 0, 0), (float("inf"), 0, 0), (0, 1, 0))),
            "flat": textured_glb(((1, 2, 3),) * 3),
            "no-index": textured_glb(edit=lambda doc: doc["accessors"][1].update(count=0)),
            "no-texture": textured_glb(edit=lambda doc: doc.update(images=[], textures=[])),
            "external-image": textured_glb(edit=lambda doc: doc["images"][0].update(uri="a.png")),
            "wrong-mime": textured_glb(edit=lambda doc: doc["images"][0].update(mimeType="image/jpeg")),
            "external-buffer": textured_glb(edit=lambda doc: doc["buffers"][0].update(uri="mesh.bin")),
            "quad-u8": mesh_glb(*QUAD[:2], uvs=QUAD[2], index_type=5121),
            "quad-u16": mesh_glb(*QUAD[:2], uvs=QUAD[2], index_type=5123),
            "quad-u32": mesh_glb(*QUAD[:2], uvs=QUAD[2], node={"rotation": [0, 0.7071068, 0, 0.7071068], "scale": [2, 2, 2]}),
            "index-beyond": mesh_glb(QUAD[0], (0, 1, 2, 0, 2, 4)),
            "index-float": mesh_glb(*QUAD[:2], edit=lambda doc: doc["accessors"][1].update(componentType=5126)),
            "index-vector": mesh_glb(*QUAD[:2], edit=lambda doc: doc["accessors"][1].update(type="VEC3")),
            "index-outside": mesh_glb(*QUAD[:2], edit=lambda doc: doc["accessors"][1].update(count=60000)),
            "index-compressed": mesh_glb(*QUAD[:2], edit=lambda doc: doc["accessors"][1].pop("bufferView")),
            "full-pbr": mesh_glb(*QUAD[:2], uvs=QUAD[2], maps={"metallicRoughness": png(), "normal": png(), "occlusion": png(), "emissive": png()},
                                 material={"pbrMetallicRoughness": {"metallicFactor": 0.25, "roughnessFactor": 0.8, "baseColorFactor": [1, 0.5, 0.25, 1]},
                                           "emissiveFactor": [1, 1, 0], "alphaMode": "MASK", "alphaCutoff": 0.3, "normalTexture": {"scale": 2},
                                           "occlusionTexture": {"strength": 0.5, "texCoord": 1}}),
            "sampler": mesh_glb(*QUAD[:2], uvs=QUAD[2], edit=lambda doc: (doc.update(samplers=[{"wrapS": 33071, "wrapT": 33648, "magFilter": 9728}]), doc["textures"][0].update(sampler=0))),
            "bad-roughness": mesh_glb(*QUAD[:2], uvs=QUAD[2], material={"pbrMetallicRoughness": {"roughnessFactor": 7}}),
            "bad-alpha": mesh_glb(*QUAD[:2], uvs=QUAD[2], material={"alphaMode": "GLASS"}),
            "bad-colour": mesh_glb(*QUAD[:2], uvs=QUAD[2], material={"pbrMetallicRoughness": {"baseColorFactor": [1, 2, 0, 1]}}),
            "points-mode": mesh_glb(*QUAD[:2], edit=lambda doc: doc["meshes"][0]["primitives"][0].update(mode=0)),
            "list": pack_glb([], b"\x00" * 4),
            "bad-primitive": pack_glb({"meshes": [{"primitives": [3]}], "images": [{}], "textures": [{}], "buffers": [{"byteLength": 4}]}, b"\x00" * 4),
            "truncated": textured_glb()[:-8],
            "not-glb": b"not a mesh at all, just text",
        }
        results = self.verdicts([(name + ".glb", data) for name, data in cases.items()])
        accepted, invalid = [], []
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, verdict in ((path.name, verdict) for path, verdict in results):
            path = Path(folder.name) / name
            path.write_bytes(cases[path.stem])
            try:
                expected = validate_glb(path)
            except ValueError:
                expected = None
            self.assertEqual(verdict["ok"], expected is not None, f"{path.stem}: page says {verdict}, Python says {expected}")
            if expected:
                accepted.append(path.stem)
                self.assertEqual((verdict["bytes"], verdict["primitives"], verdict["vertices"], verdict["triangles"]),
                                 (expected["bytes"], expected["primitives"], expected["vertices"], expected["triangles"]))
                try:
                    materials = inspect(path)
                except ValueError:
                    # The structure is sound but a material value is out of range: both sides must say so.
                    self.assertIn("materialsError", verdict, path.stem)
                    invalid.append(path.stem)
                    continue
                self.assertNotIn("materialsError", verdict, path.stem)
                self.assertEqual(verdict["images"], [[image["file"].rsplit(".", 1)[1], image["bytes"]] for image in materials["images"]])
                self.assertEqual((verdict["materials"], verdict["missingUv"]), (len(materials["materials"]), len(materials["missing_uv"])))
        self.assertEqual(accepted, ["valid", "interleaved", "no-uv", "quad-u8", "quad-u16", "quad-u32", "full-pbr", "sampler", "bad-roughness", "bad-alpha", "bad-colour", "points-mode"])
        self.assertEqual(invalid, ["bad-roughness", "bad-alpha", "bad-colour"])
        scenes = {path.stem: verdict["scene"] for path, verdict in results if verdict["ok"] and "materialsError" not in verdict}
        # What the preview will draw: UVs and texture found, node transform applied to the bounds.
        self.assertEqual(scenes["sampler"]["look"]["sampling"], [33071, 33648, True], "clamp, mirror and nearest filtering are read from the file")
        look = scenes["full-pbr"].pop("look")
        # Each map points at its own image; the occlusion map asks for UV set 1, which this mesh lacks, so it is dropped.
        self.assertEqual(look["maps"], {"base": [0, 0], "metallicRoughness": [1, 0], "normal": [2, 0], "occlusion": None, "emissive": [4, 0]})
        self.assertEqual((look["factor"], look["metallic"], look["roughness"]), ([1, 0.5, 0.25, 1], 0.25, 0.8))
        self.assertEqual((look["emissiveFactor"], look["normalScale"], look["occlusionStrength"], look["alphaMode"], look["alphaCutoff"]), ([1, 1, 0], 2, 0.5, "MASK", 0.3))
        self.assertEqual(look["sampling"], [10497, 10497, False], "no sampler: repeat, smooth")
        plain = scenes["valid"].pop("look")
        self.assertEqual(plain["maps"], {"base": None, "metallicRoughness": None, "normal": None, "occlusion": None, "emissive": None})
        self.assertEqual((plain["metallic"], plain["roughness"], plain["alphaMode"]), (1, 1, "OPAQUE"))
        for name in scenes:
            scenes[name].pop("look", None)
        self.assertEqual(scenes["quad-u16"], {"draws": 1, "textured": 1, "triangles": 2, "low": [-1, -1, 0], "high": [1, 1, 0]})
        rotated = scenes["quad-u32"]
        self.assertEqual((rotated["draws"], rotated["textured"]), (1, 1))
        for got, want in zip(rotated["low"] + rotated["high"], [0, -2, -2, 0, 2, 2]):
            self.assertAlmostEqual(got, want, places=4)
        self.assertEqual(scenes["valid"]["textured"], 0, "no UVs: drawn without texture")
        self.assertEqual(scenes["points-mode"]["triangles"], 0)

    def test_image_verdicts_match(self):
        cases = [("ok.png", png(5, 3)), ("ok.jpg", jpeg_header(640, 480)), ("ok.JPEG", jpeg_header(8, 8)), ("ok.webp", webp_header(300, 200)),
                 ("limit.jpg", jpeg_header(4000, 4000)), ("big.jpg", jpeg_header(4001, 4000)), ("huge.webp", webp_header(16384, 16384)),
                 ("renamed.jpg", png()), ("script.png", b"#!/bin/sh\necho no\n"), ("short.png", png()[:20]), ("empty.jpg", jpeg_header(0, 10)),
                 ("cut.webp", webp_header(10, 10)[:20]), ("noframe.jpg", b"\xff\xd8\xff\xda\x00\x02"), ("image.gif", png())]
        results = self.verdicts(cases)
        accepted = 0
        for (path, verdict), (name, data) in zip(results, cases):
            try:
                expected = check_image(data, path.suffix)
            except ValueError:
                expected = None
            self.assertEqual(verdict["ok"], expected is not None, f"{name}: page says {verdict}, Python says {expected}")
            if expected:
                accepted += 1
                self.assertEqual({key: verdict[key] for key in ("format", "width", "height")}, expected)
        self.assertEqual(accepted, 5)
