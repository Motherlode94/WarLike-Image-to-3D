"""Dedicated inference process; no background removal downloads."""
import sys
from contextlib import nullcontext

def main():
    import numpy as np
    import torch
    from PIL import Image
    from sf3d.system import SF3D
    from sf3d.utils import resize_foreground

    image,weights,output,device,texture,remesh=sys.argv[1:]
    if device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable; select CPU explicitly")
    with Image.open(image) as source:
        if source.width*source.height > 16000000:
            raise ValueError("Image exceeds pixel budget")
        rgba=source.convert("RGBA")
    if rgba.getchannel("A").getextrema()[0]==255 or rgba.getchannel("A").getextrema()[1]==0:
        raise ValueError("Supply an isolated foreground with a nonempty transparent background")
    rgba=resize_foreground(rgba,0.85)
    model=SF3D.from_pretrained(weights,config_name="config.yaml",weight_name="model.safetensors")
    model.to(device)
    model.eval()
    amp=torch.autocast(device_type="cuda",dtype=torch.bfloat16) if device.startswith("cuda") and torch.cuda.is_bf16_supported() else nullcontext()
    if device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()
    with torch.no_grad(),amp:
        mesh,_=model.run_image(rgba,bake_resolution=int(texture),remesh=remesh,vertex_count=-1)
    if not len(mesh.faces) or not np.isfinite(mesh.vertices).all() or not np.isfinite(mesh.bounds).all() or not np.any(mesh.extents>0):
        raise ValueError("Invalid generated geometry")
    mesh.export(output,include_normals=True)
    if device.startswith("cuda"):
        print("CUDA peak allocated bytes:",torch.cuda.max_memory_allocated())

if __name__=="__main__":
    main()
