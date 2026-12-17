"""Fixtures built in memory: a real PNG and a real, minimal textured GLB. No asset is committed."""
import json
import struct
import zlib

def png(width=2, height=2):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"\x80\x80\x80\xff" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

def jpeg_header(width, height):
    """SOI, an APP0 segment and a baseline frame header: enough for header inspection only."""
    return (b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
            + b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00")

def webp_header(width, height):
    """RIFF container with an extended (VP8X) header: enough for header inspection only."""
    body = b"WEBPVP8X" + struct.pack("<I", 10) + b"\x00" * 4 + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    return b"RIFF" + struct.pack("<I", len(body)) + body

def pack_glb(doc, binary=None):
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    chunks = struct.pack("<I4s", len(text), b"JSON") + text
    if binary is not None:
        binary += b"\x00" * (-len(binary) % 4)
        chunks += struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks

TRIANGLE = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))

def textured_glb(positions=TRIANGLE, *, edit=None, binary_edit=None):
    """One textured triangle. `edit(doc)` and `binary_edit(bytes)` let a test break one thing."""
    vertices = b"".join(struct.pack("<3f", *p) for p in positions)
    indices = struct.pack("<3H", 0, 1, 2) + b"\x00\x00"
    image = png()
    binary = vertices + indices + image
    doc = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(binary)}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(vertices)},
                           {"buffer": 0, "byteOffset": len(vertices), "byteLength": 6},
                           {"buffer": 0, "byteOffset": len(vertices) + len(indices), "byteLength": len(image)}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(positions), "type": "VEC3"},
                         {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"}],
           "images": [{"bufferView": 2, "mimeType": "image/png"}], "textures": [{"source": 0}],
           "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}]}
    if edit:
        edit(doc)
    if binary_edit:
        binary = binary_edit(binary)
    return pack_glb(doc, binary)
