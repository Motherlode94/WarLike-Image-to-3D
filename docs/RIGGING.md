# I3D.08 — Experimental template-based rigging

Requires Blender and an explicitly supplied rigged GLB template. The static source mesh must already be aligned with the template in world space, including scale and rest pose. No automatic anatomy detection or alignment is provided.

```sh
python -m warlike_i3d rig source.glb --template skeleton.glb --output outputs/rig-job --blender /path/to/blender
```

The worker removes the template's visible mesh, binds the source using Blender automatic weights, checks every source vertex has deform-bone weights, and exports a new GLB with the armature and exportable template animations. It records input/output hashes, bone and vertex counts, and exported animation count. Original files are unchanged. Zero exported animations is possible; no new animation clips are invented. The caller must own or have permission to use the template and its animations. No automatic retargeting, motion generation, deformation quality certification or Blender execution evidence yet. CPU tests check input rejection only.
