"""Blender background worker for static meshes only."""
import json
import math
from pathlib import Path
import sys
import bpy

def meshes():
    return [o for o in bpy.context.scene.objects if o.type=="MESH"]

def triangle_count():
    total=0
    for obj in meshes():
        obj.data.calc_loop_triangles()
        total+=len(obj.data.loop_triangles)
    return total

def check_static():
    if any(o.type=="ARMATURE" or o.animation_data or (o.type=="MESH" and o.data.shape_keys) for o in bpy.context.scene.objects):
        raise ValueError("Rigged, animated and morph-target assets require a separate pipeline")
    if bpy.data.actions:
        raise ValueError("Animated assets unsupported")

def inspect():
    if not meshes():
        raise ValueError("No meshes")
    for obj in meshes():
        if not obj.data.polygons or any(not all(math.isfinite(v) for v in vert.co) for vert in obj.data.vertices):
            raise ValueError("Empty or invalid mesh")
    return triangle_count()

def main():
    source,folder,ratios=sys.argv[sys.argv.index("--")+1:]
    folder=Path(folder)
    levels=[]
    baseline=None
    for index,ratio in enumerate(json.loads(ratios)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=source)
        check_static()
        count=inspect()
        if baseline is None:
            baseline=count
        if index:
            for obj in meshes():
                if len(obj.data.polygons)<2:
                    continue
                bpy.context.view_layer.objects.active=obj
                obj.select_set(True)
                modifier=obj.modifiers.new("W3D LOD","DECIMATE")
                modifier.decimate_type="COLLAPSE"
                modifier.ratio=ratio
                modifier.use_collapse_triangulate=True
                bpy.ops.object.modifier_apply(modifier=modifier.name)
                obj.select_set(False)
        actual=inspect()
        if actual>baseline:
            raise ValueError("Unexpected triangle increase")
        path=folder/f"lod{index}.glb"
        if index==0:
            # LOD0 is byte-identical to the source rather than a re-export.
            import shutil
            shutil.copyfile(source,path)
        else:
            bpy.ops.export_scene.gltf(filepath=str(path),export_format="GLB",export_animations=False)
        levels.append({"level":index,"requested_ratio":ratio,"triangles":actual,"actual_ratio":actual/baseline})
    (folder/"lod-evidence.json").write_text(json.dumps({"blender":bpy.app.version_string,"source_triangles":baseline,"levels":levels},indent=2),encoding="utf-8")

if __name__=="__main__":
    main()
