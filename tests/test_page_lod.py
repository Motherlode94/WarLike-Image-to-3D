import collections
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from support import colour_png, cube, grid, mesh_glb, textured_glb, torus
from warlike_i3d.materials import inspect, read_glb
from warlike_i3d.triposr import validate_glb

ROOT = Path(__file__).resolve().parent.parent
TEXTURE = colour_png(16, 16, lambda x, y: (200, 100 + 8 * x, 50 + 8 * y, 255))

def read_mesh(path):
    """Positions, UVs and indices of the first primitive, read independently of the page."""
    _, doc, binary = read_glb(path)
    primitive = doc["meshes"][0]["primitives"][0]
    def values(index, kind, size):
        accessor = doc["accessors"][index]
        view = doc["bufferViews"][accessor["bufferView"]]
        step = struct.calcsize(kind) * size
        return [struct.unpack_from("<" + kind * size, binary, view.get("byteOffset", 0) + k * step) for k in range(accessor["count"])]
    indices = doc["accessors"][primitive["indices"]]
    kind = {5121: "B", 5123: "H", 5125: "I"}[indices["componentType"]]
    uvs = values(primitive["attributes"]["TEXCOORD_0"], "f", 2) if "TEXCOORD_0" in primitive["attributes"] else None
    return values(primitive["attributes"]["POSITION"], "f", 3), uvs, [row[0] for row in values(primitive["indices"], kind, 1)], doc

def edge_uses(positions, indices):
    """How many triangles use each edge once vertices at the same position are merged."""
    uses = collections.Counter()
    for t in range(0, len(indices), 3):
        corners = [positions[i] for i in indices[t:t + 3]]
        for k in range(3):
            uses[frozenset((corners[k], corners[(k + 1) % 3]))] += 1
    return collections.Counter(uses.values())

def area(positions, indices):
    total = 0
    for t in range(0, len(indices), 3):
        a, b, c = (positions[i] for i in indices[t:t + 3])
        u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
        total += math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2
    return total

@unittest.skipUnless(shutil.which("node"), "Node.js runs the page's simplifier outside a browser")
class PageLodTests(unittest.TestCase):
    """Levels of detail made by index.html, judged by the Python checks and by plain geometry."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def lod(self, source, ratio, tolerance=None):
        (self.root / "source.glb").write_bytes(source)
        out = self.root / f"lod-{ratio}-{tolerance}.glb"
        env = dict(os.environ, **({"W3D_LOD_TOLERANCE": str(tolerance)} if tolerance else {}))
        result = json.loads(subprocess.run(["node", str(ROOT / "tests" / "page_check.mjs"), str(ROOT / "index.html"), "--lod", str(ratio), str(out), str(self.root / "source.glb")],
                                           check=True, capture_output=True, text=True, timeout=120, env=env).stdout)
        return result, out

    def test_closed_seamed_mesh_is_reduced_without_cracks_or_new_vertices(self):
        positions, indices, uvs = torus()
        source = mesh_glb(positions, indices, uvs=uvs, image=TEXTURE, node={"translation": [3, 0, 0]})
        (self.root / "source.glb").write_bytes(source)
        original_positions, original_uvs, original_indices, original_doc = read_mesh(self.root / "source.glb")
        self.assertEqual(edge_uses(original_positions, original_indices), {2: 3456})
        pairs = set(zip(original_positions, original_uvs))
        texture = inspect(self.root / "source.glb")["images"]
        for ratio in (0.5, 0.25, 0.1):
            result, out = self.lod(source, ratio)
            self.assertEqual((result["ok"], result["sourceTriangles"]), (True, 2304))
            evidence = validate_glb(out)
            self.assertEqual(evidence["triangles"], result["triangles"])
            if ratio >= 0.25:
                self.assertEqual(result["triangles"], round(2304 * ratio))
            else:
                # Too coarse for the allowed deviation: the reduction stops early and says how far it got.
                self.assertGreater(result["triangles"], round(2304 * ratio))
                self.assertLess(result["triangles"], 2304 * 0.2)
            self.assertLessEqual(result["error"], 0.01 + 1e-9)
            lod_positions, lod_uvs, lod_indices, doc = read_mesh(out)
            # Closed before, closed after: every edge is still shared by exactly two triangles.
            self.assertEqual(set(edge_uses(lod_positions, lod_indices)), {2}, f"cracks at {ratio}")
            # Nothing invented: each vertex is a source vertex with its own UV.
            self.assertLessEqual(set(zip(lod_positions, lod_uvs)), pairs)
            # The surface stays on the torus (tube radius 0.4) and keeps most of its area.
            for t in range(0, len(lod_indices), 3):
                x, y, z = (sum(lod_positions[i][k] for i in lod_indices[t:t + 3]) / 3 for k in range(3))
                self.assertLess(abs(math.hypot(math.hypot(x, z) - 1, y) - 0.4), 0.09)
            self.assertGreater(area(lod_positions, lod_indices), 0.9 * area(original_positions, original_indices))
            # Texture bytes, material and scene node are carried over unchanged.
            self.assertEqual([(image["bytes"], image["sha256"]) for image in inspect(out)["images"]], [(image["bytes"], image["sha256"]) for image in texture])
            self.assertEqual((doc["materials"], doc["nodes"], doc["scenes"]), (original_doc["materials"], original_doc["nodes"], original_doc["scenes"]))

    def test_reduction_stops_before_deforming_the_model(self):
        positions, indices, uvs = torus()
        source = mesh_glb(positions, indices, uvs=uvs, image=TEXTURE)
        def deviation(path):
            lod_positions, _, lod_indices, _ = read_mesh(path)
            worst = 0
            for t in range(0, len(lod_indices), 3):
                x, y, z = (sum(lod_positions[i][k] for i in lod_indices[t:t + 3]) / 3 for k in range(3))
                worst = max(worst, abs(math.hypot(math.hypot(x, z) - 1, y) - 0.4))
            return worst
        bounded, bounded_file = self.lod(source, 0.03)
        forced, forced_file = self.lod(source, 0.03, tolerance=1000)
        # Without the bound the target is reached, at the price of the shape; with it, the shape wins.
        self.assertLessEqual(forced["triangles"], 72)
        self.assertGreater(bounded["triangles"], 3 * forced["triangles"])
        self.assertLess(deviation(bounded_file), 0.08)
        self.assertGreater(deviation(forced_file), 2 * deviation(bounded_file))
        self.assertGreater(forced["error"], 3 * bounded["error"])
        self.assertEqual(set(edge_uses(*[read_mesh(bounded_file)[k] for k in (0, 2)])), {2})

    def test_open_border_keeps_its_outline(self):
        positions, indices, uvs = grid()
        result, out = self.lod(mesh_glb(positions, indices, uvs=uvs, image=TEXTURE), 0.25)
        self.assertTrue(result["ok"])
        # A border collapse removes one triangle, an inner one two: the target can be passed by one.
        self.assertIn(result["triangles"], (71, 72))
        lod_positions, _, lod_indices, _ = read_mesh(out)
        self.assertEqual([(min(p[k] for p in lod_positions), max(p[k] for p in lod_positions)) for k in (0, 2)], [(-1, 1), (-1, 1)])
        uses = edge_uses(lod_positions, lod_indices)
        self.assertEqual(set(uses), {1, 2})
        flat = [(x, 0, z) for x, _, z in lod_positions]
        self.assertAlmostEqual(area(flat, lod_indices), 4, places=5, msg="the sheet still covers its whole square")

    def test_corners_where_three_charts_meet_are_never_moved(self):
        positions, indices, uvs = cube()
        result, out = self.lod(mesh_glb(positions, indices, uvs=uvs, image=TEXTURE), 0.1)
        # Nothing can be removed from this mesh: the result says so instead of breaking it.
        self.assertEqual((result["ok"], result["triangles"], result["sourceTriangles"]), (True, 12, 12))
        self.assertEqual(validate_glb(out)["triangles"], 12)

    def test_full_ratio_rewrites_the_same_geometry(self):
        positions, indices, uvs = torus(12, 6)
        source = mesh_glb(positions, indices, uvs=uvs, image=TEXTURE)
        result, out = self.lod(source, 1)
        self.assertEqual(result["triangles"], 144)
        (self.root / "source.glb").write_bytes(source)
        self.assertEqual(read_mesh(out)[:3], read_mesh(self.root / "source.glb")[:3])

    def test_unindexed_triangle_is_handled(self):
        result, out = self.lod(textured_glb(), 0.5)
        self.assertEqual((result["ok"], result["triangles"]), (True, 1))
        self.assertEqual(validate_glb(out)["vertices"], 3)

    def test_rigged_animated_and_morph_models_are_refused(self):
        positions, indices, uvs = torus(12, 6)
        for edit in (lambda doc: doc.update(skins=[{"joints": [0]}]), lambda doc: doc.update(animations=[{"channels": [], "samplers": []}]),
                     lambda doc: doc["meshes"][0]["primitives"][0].update(targets=[{"POSITION": 0}])):
            result, out = self.lod(mesh_glb(positions, indices, uvs=uvs, edit=edit), 0.5)
            self.assertEqual(result["ok"], False)
            self.assertFalse(out.exists())
        result, _ = self.lod(mesh_glb(positions, indices, uvs=uvs), 0)
        self.assertEqual(result["ok"], False)
