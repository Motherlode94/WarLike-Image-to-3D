import struct
import tempfile
import unittest
from pathlib import Path
from support import QUAD, TRIANGLE, mesh_glb, pack_glb, textured_glb
from warlike_i3d.materials import read_glb
from warlike_i3d.triposr import validate_glb

class GlbValidationTests(unittest.TestCase):
    def check(self, data):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "mesh.glb"
            path.write_bytes(data)
            return validate_glb(path)

    def refused(self, data, message):
        with self.assertRaisesRegex(ValueError, message):
            self.check(data)

    def test_textured_triangle_is_accepted_and_measured(self):
        data = textured_glb()
        evidence = self.check(data)
        self.assertEqual((evidence["bytes"], evidence["primitives"], evidence["vertices"]), (len(data), 1, 3))
        self.assertEqual(len(evidence["sha256"]), 64)

    def test_whatever_passes_can_be_read_by_material_and_rigging_tools(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "mesh.glb"
            path.write_bytes(textured_glb())
            validate_glb(path)
            read_glb(path)

    def test_header_without_geometry_is_refused(self):
        # Accepted before: JSON naming a mesh and a texture, with no binary data behind them.
        doc = {"meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}], "images": [{}], "textures": [{}]}
        self.refused(pack_glb(doc), "JSON and BIN")
        self.refused(pack_glb({**doc, "buffers": [{"byteLength": 4}]}, b"\x00" * 4), "POSITION accessor")

    def test_positions_must_be_inside_the_binary_chunk(self):
        self.refused(textured_glb(edit=lambda doc: doc["accessors"][0].update(count=4000)), "outside BIN")
        self.refused(textured_glb(edit=lambda doc: doc["accessors"][0].update(count=0)), "non-empty float VEC3")
        self.refused(textured_glb(edit=lambda doc: doc["accessors"][0].update(componentType=5123)), "non-empty float VEC3")
        self.refused(textured_glb(edit=lambda doc: doc["accessors"][0].pop("bufferView")), "Compressed or sparse")

    def test_broken_geometry_is_refused(self):
        self.refused(textured_glb(((0, 0, 0), (float("nan"), 0, 0), (0, 1, 0))), "Non-finite")
        self.refused(textured_glb(((0, 0, 0), (float("inf"), 0, 0), (0, 1, 0))), "Non-finite")
        self.refused(textured_glb(((1, 2, 3),) * 3), "Degenerate bounds")
        self.refused(textured_glb(edit=lambda doc: doc["accessors"][1].update(count=0)), "Empty index buffer")

    def test_indices_must_point_at_real_vertices(self):
        positions, indices, uvs = QUAD
        for index_type in (5121, 5123, 5125):
            evidence = self.check(mesh_glb(positions, indices, uvs=uvs, index_type=index_type))
            self.assertEqual((evidence["vertices"], evidence["triangles"]), (4, 2))
        self.refused(mesh_glb(positions, (0, 1, 2, 0, 2, 4)), "beyond the vertex buffer")
        self.refused(mesh_glb(positions, indices, edit=lambda doc: doc["accessors"][1].update(componentType=5126)), "unsigned integer")
        self.refused(mesh_glb(positions, indices, edit=lambda doc: doc["accessors"][1].update(type="VEC3")), "unsigned integer")
        self.refused(mesh_glb(positions, indices, edit=lambda doc: doc["accessors"][1].update(count=60000)), "Indices outside BIN")
        self.refused(mesh_glb(positions, indices, edit=lambda doc: doc["accessors"][1].pop("bufferView")), "Compressed or sparse")

    def test_triangles_are_counted_for_triangle_primitives_only(self):
        self.assertEqual(self.check(textured_glb())["triangles"], 1)
        points = mesh_glb(*QUAD[:2], edit=lambda doc: doc["meshes"][0]["primitives"][0].update(mode=0))
        self.assertEqual(self.check(points)["triangles"], 0)

    def test_textures_must_be_embedded_images(self):
        self.refused(textured_glb(edit=lambda doc: doc.update(images=[], textures=[])), "No texture atlas")
        self.refused(textured_glb(edit=lambda doc: doc["images"][0].update(uri="https://example.invalid/a.png")), "External")
        self.refused(textured_glb(edit=lambda doc: doc["images"][0].update(mimeType="image/jpeg")), "mismatched image")
        self.refused(textured_glb(edit=lambda doc: doc["buffers"][0].update(uri="mesh.bin")), "external GLB buffer")

    def test_interleaved_positions_are_read_with_their_stride(self):
        packed = b"".join(struct.pack("<3f", *p) + b"\xff" * 4 for p in TRIANGLE)
        def edit(doc):
            doc["bufferViews"][0].update(byteStride=16)
        def binary(data):
            return packed + data[36:]
        # The stride-16 vertices take 48 bytes instead of 36: shift the other views.
        def shift(doc):
            edit(doc)
            doc["bufferViews"][0]["byteLength"] = 48
            for view in doc["bufferViews"][1:]:
                view["byteOffset"] += 12
            doc["buffers"][0]["byteLength"] += 12
        self.assertEqual(self.check(textured_glb(edit=shift, binary_edit=binary))["vertices"], 3)

    def test_malformed_json_is_a_value_error(self):
        for doc in ([], {"meshes": [{"primitives": [3]}], "images": [{}], "textures": [{}], "buffers": [{"byteLength": 4}]},
                    {"meshes": 7, "buffers": [{"byteLength": 4}]}, {"buffers": "x"}):
            with self.assertRaises(ValueError, msg=repr(doc)):
                self.check(pack_glb(doc, b"\x00" * 4))
