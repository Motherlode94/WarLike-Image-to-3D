"""Run in the upstream environment; input must be prepared on a gray background."""
import sys
from pathlib import Path

def main():
    import numpy as np
    import torch
    import trimesh
    from PIL import Image
    from tsr.system import TSR
    from tsr.bake_texture import bake_texture

    image, weights, output, device, resolution, texture = sys.argv[1:]
    if device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable; choose CPU explicitly")
    with Image.open(image) as source:
        if source.width*source.height > 16000000:
            raise ValueError("Image exceeds pixel budget")
        source.load()
        rgba = source.convert("RGBA")
        rgb = Image.new("RGB", rgba.size, (128, 128, 128))
        rgb.paste(rgba, mask=rgba.getchannel("A"))
    model = TSR.from_pretrained(weights, config_name="config.yaml", weight_name="model.ckpt")
    model.renderer.set_chunk_size(4096)
    model.to(device)
    with torch.no_grad():
        codes = model([rgb], device=device)
        mesh = model.extract_mesh(codes, False, resolution=int(resolution))[0]
        baked = bake_texture(mesh, model, codes[0], int(texture))
    atlas = Image.fromarray((np.clip(baked["colors"][:, :, :3], 0, 1)*255).astype(np.uint8)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    vertices = mesh.vertices[baked["vmapping"]]
    if not np.isfinite(vertices).all() or not np.isfinite(baked["uvs"]).all() or not len(baked["indices"]):
        raise ValueError("Invalid geometry")
    visual = trimesh.visual.texture.TextureVisuals(uv=baked["uvs"], image=atlas)
    result = trimesh.Trimesh(vertices=vertices, faces=baked["indices"], visual=visual, process=False)
    if not np.isfinite(result.bounds).all() or not np.any(result.extents > 0):
        raise ValueError("Invalid bounds")
    Path(output).write_bytes(result.export(file_type="glb"))

if __name__ == "__main__":
    main()
