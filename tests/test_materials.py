import json
import struct
import tempfile
import unittest
from pathlib import Path
from warlike_i3d.materials import inspect

# Synthetic signature-only texture; these tests do not certify image decoding.
PNG=b"\x89PNG\r\n\x1a\nfixture"
def glb(doc,data):
    j=json.dumps(doc).encode()
    j+=b" "*(-len(j)%4)
    b=data+b"\x00"*(-len(data)%4)
    return struct.pack("<4sII",b"glTF",2,12+8+len(j)+8+len(b))+struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(b),b"BIN\x00")+b

def fixture():
    return {"asset":{"version":"2.0"},"buffers":[{"byteLength":len(PNG)}],
        "bufferViews":[{"buffer":0,"byteLength":len(PNG)}],
        "images":[{"bufferView":0,"mimeType":"image/png"}],"textures":[{"source":0}],
        "materials":[{"pbrMetallicRoughness":{"baseColorTexture":{"index":0},"metallicRoughnessTexture":{"index":0}}}],
        "meshes":[{"primitives":[{"material":0,"attributes":{"POSITION":0,"TEXCOORD_0":1}}]}]}

class MaterialTests(unittest.TestCase):
    def run_fixture(self,doc,callback):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source.glb"
            source.write_bytes(glb(doc,PNG))
            callback(source,root)

    def test_extraction_preserves_bytes_and_channels(self):
        def check(source,root):
            original=source.read_bytes()
            r=inspect(source,root/"maps")
            self.assertEqual((root/"maps/texture-000.png").read_bytes(),PNG)
            self.assertEqual(source.read_bytes(),original)
            self.assertEqual(r["missing_uv"],[])
            self.assertIn("G roughness, B metallic",r["materials"][0]["maps"]["metallicRoughness"]["channels"])
        self.run_fixture(fixture(),check)

    def test_missing_uv_reported(self):
        d=fixture()
        del d["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"]
        self.run_fixture(d,lambda s,r:self.assertEqual(len(inspect(s)["missing_uv"]),2))

    def test_out_of_bounds_image_rejected(self):
        d=fixture()
        d["bufferViews"][0]["byteLength"]=9999
        def check(s,r):
            with self.assertRaisesRegex(ValueError,"outside BIN"):
                inspect(s,r/"maps")
            self.assertFalse((r/"maps").exists())
        self.run_fixture(d,check)

    def test_external_image_rejected(self):
        d=fixture()
        d["images"][0]["uri"]="https://example.invalid/a.png"
        def check(s,r):
            with self.assertRaisesRegex(ValueError,"External"):
                inspect(s)
        self.run_fixture(d,check)

    def test_invalid_factor_rejected(self):
        d=fixture()
        d["materials"][0]["pbrMetallicRoughness"]["roughnessFactor"]=2
        def check(s,r):
            with self.assertRaisesRegex(ValueError,"roughness"):
                inspect(s)
        self.run_fixture(d,check)
