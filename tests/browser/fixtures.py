"""Write the files the browser checks open. Everything is built in memory; nothing is a model output.

    python tests/browser/fixtures.py DIRECTORY
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from support import QUAD, colour_png, mesh_glb, png, torus  # noqa: E402

def flat(colour):
    return colour_png(8, 8, lambda x, y: colour)

def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    orange = flat((200, 120, 60, 255))
    dielectric = {"pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.6}}
    def quad(name, **options):
        (folder / f"{name}.glb").write_bytes(mesh_glb(*QUAD[:2], uvs=QUAD[2], **options))
    # One quad per material feature, each differing from "plain" by that feature only.
    quad("plain", image=orange, material=dielectric)
    quad("emissive", image=orange, maps={"emissive": flat((0, 0, 255, 255))},
         material={"pbrMetallicRoughness": {"baseColorFactor": [0, 0, 0, 1], "metallicFactor": 0, "roughnessFactor": 1}, "emissiveFactor": [1, 1, 1]})
    quad("metal", image=orange, material={"pbrMetallicRoughness": {"metallicFactor": 1, "roughnessFactor": 0.6}})
    quad("normal", image=orange, material=dielectric, maps={"normal": flat((30, 128, 160, 255))})
    quad("occlusion", image=orange, material=dielectric, maps={"occlusion": flat((0, 0, 0, 255))})
    quad("mask", image=colour_png(8, 8, lambda x, y: (200, 120, 60, 255 if x < 4 else 0)), material={**dielectric, "alphaMode": "MASK"})
    # Factors say rough metal, the map says the dielectric of "plain": the map must win.
    quad("mrmap", image=orange, material={"pbrMetallicRoughness": {"metallicFactor": 1, "roughnessFactor": 1}}, maps={"metallicRoughness": flat((0, 153, 0, 255))})
    quad("single-sided-back", image=orange, material=dielectric, node={"rotation": [0, 1, 0, 0]})
    quad("double-sided-back", image=orange, material={**dielectric, "doubleSided": True}, node={"rotation": [0, 1, 0, 0]})
    # A closed torus, red and green stripes, with relief and metallic bands, under a rotated node.
    positions, indices, uvs = torus(160, 80)
    stripes = colour_png(256, 64, lambda x, y: (230, 40, 40, 255) if (x // 32) % 2 == 0 else (40, 200, 60, 255))
    relief = colour_png(64, 64, lambda x, y: (128 + int(90 * math.sin(x * 0.8)), 128 + int(90 * math.sin(y * 0.8)), 200, 255))
    bands = colour_png(64, 64, lambda x, y: (0, 60 if (y // 16) % 2 else 220, 255 if (x // 16) % 2 else 0, 255))
    (folder / "torus.glb").write_bytes(mesh_glb(positions, indices, uvs=uvs, image=stripes, node={"rotation": [0.2588, 0, 0, 0.9659]},
                                                maps={"metallicRoughness": bands, "normal": relief}))
    (folder / "image.png").write_bytes(png(64, 64))
    (folder / "not-an-image.png").write_bytes(b"not an image")

if __name__ == "__main__":
    main(sys.argv[1])
