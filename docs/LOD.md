# I3D.06 — Experimental static mesh optimization

Requires an installed Blender 4.x or newer; exact compatibility must be tested. No inference GPU required. Run:

```sh
python -m warlike_i3d optimize input.glb --output outputs/lod-job --blender /path/to/blender
```

Master and LOD0 are byte-identical copies. Each lower LOD is independently decimated from the master using Blender collapse decimation, not from an already reduced LOD. Defaults: 100%, 50%, 25%, 10%, 5%. Actual triangle counts, ratios, file sizes and hashes are recorded. Original files are not overwritten. Animated, skinned and morph-target models are rejected. Blender may change texture encoding or UV/material appearance on re-export; pixel equality and visual fidelity of reduced LODs are not certified. This is decimation, not semantic quad retopology. No automatic repair of holes, manifold topology or collisions. Each generated LOD needs visual and glTF conformance checks before publication. No real Blender run has been certified yet.
