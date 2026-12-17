"""Run upstream inference and PBR export in an isolated Python environment."""
import json
import sys
from pathlib import Path

def main():
    import torch
    from PIL import Image
    from trellis2.pipelines import Trellis2ImageTo3DPipeline
    import o_voxel

    image,weights,output,pipeline,texture,triangles,seed=sys.argv[1:]
    if sys.platform!="linux" or not torch.cuda.is_available():
        raise RuntimeError("TRELLIS.2 requires a supported Linux NVIDIA CUDA host")
    props=torch.cuda.get_device_properties(0)
    # 24 GB-class GPU; allow driver-reserved memory on nominal 24 GB devices.
    if props.total_memory<23*1024**3:
        raise RuntimeError("TRELLIS.2 requires a 24 GB-class GPU")
    with Image.open(image) as source:
        if source.width*source.height>16000000:
            raise ValueError("Image exceeds pixel budget")
        rgba=source.convert("RGBA")
    alpha=rgba.getchannel("A")
    if alpha.getextrema()[0]==255 or alpha.getextrema()[1]<205:
        raise ValueError("Use an isolated foreground with transparent background")
    torch.cuda.reset_peak_memory_stats()
    model=Trellis2ImageTo3DPipeline.from_pretrained(weights)
    model.cuda()
    with torch.no_grad():
        mesh=model.run(rgba,seed=int(seed),pipeline_type=pipeline)[0]
        if not len(mesh.faces) or not torch.isfinite(mesh.vertices).all().item():
            raise ValueError("Invalid generated geometry")
        mesh.simplify(16777216)
        glb=o_voxel.postprocess.to_glb(vertices=mesh.vertices,faces=mesh.faces,
            attr_volume=mesh.attrs,coords=mesh.coords,attr_layout=mesh.layout,
            voxel_size=mesh.voxel_size,aabb=[[-.5,-.5,-.5],[.5,.5,.5]],
            decimation_target=int(triangles),texture_size=int(texture),remesh=True,
            remesh_band=1,remesh_project=0,verbose=True)
    glb.export(output,extension_webp=False)
    Path(output).with_name("gpu.json").write_text(json.dumps({
        "name":props.name,"total_bytes":props.total_memory,
        "peak_allocated_bytes":torch.cuda.max_memory_allocated(),
        "torch":str(torch.__version__),"cuda":torch.version.cuda
    },indent=2),encoding="utf-8")

if __name__=="__main__":
    main()
