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

def colour_png(width, height, pixel):
    """RGBA PNG whose pixel (x, y) is pixel(x, y) -> (r, g, b, a)."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"".join(bytes(pixel(x, y)) for x in range(width)) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

INDEX_FORMATS = {5121: "B", 5123: "H", 5125: "I"}

MAP_SLOTS = {"metallicRoughness": ("pbrMetallicRoughness", "metallicRoughnessTexture"), "normal": (None, "normalTexture"),
             "occlusion": (None, "occlusionTexture"), "emissive": (None, "emissiveTexture")}

def mesh_glb(positions, indices, *, uvs=None, image=None, index_type=5125, node=None, edit=None, maps=None, material=None):
    """An indexed, optionally UV-mapped mesh with one embedded base-colour texture, under one scene node.

    `maps` adds further embedded PNGs by slot (metallicRoughness, normal, occlusion, emissive);
    `material` is merged into the glTF material (factors, alphaMode…).
    """
    image = image or png()
    maps = maps or {}
    blocks = [b"".join(struct.pack("<3f", *p) for p in positions),
              b"".join(struct.pack("<" + INDEX_FORMATS[index_type], i) for i in indices)]
    if uvs is not None:
        blocks.append(b"".join(struct.pack("<2f", *uv) for uv in uvs))
    first_image = len(blocks)
    blocks.append(image)
    blocks.extend(maps.values())
    views, binary = [], b""
    for block in blocks:
        binary += b"\x00" * (-len(binary) % 4)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(block)})
        binary += block
    attributes = {"POSITION": 0}
    accessors = [{"bufferView": 0, "componentType": 5126, "count": len(positions), "type": "VEC3"},
                 {"bufferView": 1, "componentType": index_type, "count": len(indices), "type": "SCALAR"}]
    if uvs is not None:
        attributes["TEXCOORD_0"] = 2
        accessors.append({"bufferView": 2, "componentType": 5126, "count": len(uvs), "type": "VEC2"})
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, **(node or {})}],
           "buffers": [{"byteLength": len(binary)}], "bufferViews": views, "accessors": accessors,
           "images": [{"bufferView": first_image + i, "mimeType": "image/png"} for i in range(1 + len(maps))],
           "textures": [{"source": i} for i in range(1 + len(maps))],
           "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
           "meshes": [{"primitives": [{"attributes": attributes, "indices": 1, "material": 0}]}]}
    look = doc["materials"][0]
    for number, slot in enumerate(maps, 1):
        group, key = MAP_SLOTS[slot]
        (look[group] if group else look)[key] = {"index": number}
    for key, value in (material or {}).items():
        if isinstance(value, dict) and isinstance(look.get(key), dict):
            look[key].update(value)
        else:
            look[key] = value
    if edit:
        edit(doc)
    return pack_glb(doc, binary)

QUAD = (((-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)), (0, 1, 2, 0, 2, 3), ((0, 1), (1, 1), (1, 0), (0, 0)))

def torus(columns=48, rows=24):
    """A closed torus with one UV chart: its two seams are duplicated vertices at identical positions."""
    import math
    positions, uvs, indices = [], [], []
    for i in range(columns + 1):
        for j in range(rows + 1):
            # Wrap-around rows reuse exact values so both sides of a seam share one position.
            cu, su = (1.0, 0.0) if i in (0, columns) else (math.cos(i / columns * 2 * math.pi), math.sin(i / columns * 2 * math.pi))
            cv, sv = (1.0, 0.0) if j in (0, rows) else (math.cos(j / rows * 2 * math.pi), math.sin(j / rows * 2 * math.pi))
            radius = 1 + 0.4 * cv
            positions.append((radius * cu, 0.4 * sv, radius * su))
            uvs.append((i / columns, j / rows))
    for i in range(columns):
        for j in range(rows):
            a = i * (rows + 1) + j
            b = a + rows + 1
            indices += [a, b, a + 1, a + 1, b, b + 1]
    return positions, indices, uvs

def grid(cells=12):
    """An open, gently waved square sheet from -1 to 1: one border, no seam."""
    import math
    positions = [(2 * i / cells - 1, 0.1 * math.sin(3 * i / cells) * math.cos(2 * j / cells), 2 * j / cells - 1) for i in range(cells + 1) for j in range(cells + 1)]
    uvs = [(i / cells, j / cells) for i in range(cells + 1) for j in range(cells + 1)]
    indices = []
    for i in range(cells):
        for j in range(cells):
            a = i * (cells + 1) + j
            b = a + cells + 1
            indices += [a, a + 1, b, a + 1, b + 1, b]
    return positions, indices, uvs

def cube():
    """A cube with one UV chart per face: every vertex is a corner where three charts meet."""
    faces = [((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), ((1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)),
             ((1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)), ((-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)),
             ((-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)), ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1))]
    positions = [corner for face in faces for corner in face]
    uvs = [uv for _ in faces for uv in ((0, 0), (1, 0), (1, 1), (0, 1))]
    indices = [index for face in range(6) for index in (4 * face, 4 * face + 1, 4 * face + 2, 4 * face, 4 * face + 2, 4 * face + 3)]
    return positions, indices, uvs
