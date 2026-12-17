"""Blender worker: bind an aligned static model to an explicit rig template."""
import json
from pathlib import Path
import sys
import bpy

def main():
    source,template,folder=sys.argv[sys.argv.index("--")+1:]
    folder=Path(folder)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=template)
    rigs=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
    if len(rigs)!=1:
        raise ValueError("Exactly one template armature required")
    rig=rigs[0]
    rig.data.pose_position="REST"
    # Keep the template skeleton and actions, not its visible geometry.
    for obj in list(bpy.context.scene.objects):
        if obj.type=="MESH":
            bpy.data.objects.remove(obj,do_unlink=True)
    before=set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=source)
    meshes=[o for o in bpy.data.objects if o not in before and o.type=="MESH"]
    if not meshes:
        raise ValueError("No source mesh")
    if any(o.data.shape_keys or o.animation_data for o in meshes):
        raise ValueError("Animated or morph-target source unsupported")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        world=obj.matrix_world.copy()
        obj.parent=None
        obj.matrix_world=world
        obj.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    bones={b.name for b in rig.data.bones if b.use_deform}
    total=0
    for obj in meshes:
        groups={g.index for g in obj.vertex_groups if g.name in bones}
        if not any(m.type=="ARMATURE" and m.object==rig for m in obj.modifiers):
            raise ValueError("Missing armature modifier")
        for vertex in obj.data.vertices:
            if sum(g.weight for g in vertex.groups if g.group in groups)<=1e-8:
                raise ValueError("Unweighted vertex: automatic binding failed")
            total+=1
    rig.data.pose_position="POSE"
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for obj in meshes:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(folder/"rigged.glb"),export_format="GLB",use_selection=True,export_animations=True)
    (folder/"rig-evidence.json").write_text(json.dumps({"blender":bpy.app.version_string,"bones":len(rig.data.bones),"weighted_vertices":total,"mesh_count":len(meshes)},indent=2),encoding="utf-8")

if __name__=="__main__":
    main()
