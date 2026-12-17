# I3D.06 — Experimental static mesh optimization

Requires an installed Blender 4.x or newer; exact compatibility must be tested. No inference GPU required. Run:

```sh
python -m warlike_i3d optimize input.glb --output outputs/lod-job --blender /path/to/blender
```

Master and LOD0 are byte-identical copies. Each lower LOD is independently decimated from the master using Blender collapse decimation, not from an already reduced LOD. Defaults: 100%, 50%, 25%, 10%, 5%. Actual triangle counts, ratios, file sizes and hashes are recorded. Original files are not overwritten. Animated, skinned and morph-target models are rejected. Blender may change texture encoding or UV/material appearance on re-export; pixel equality and visual fidelity of reduced LODs are not certified. This is decimation, not semantic quad retopology. No automatic repair of holes, manifold topology or collisions. Each generated LOD needs visual and glTF conformance checks before publication. No real Blender run has been certified yet.

## In the browser

`index.html` can also make levels of detail itself, with no Blender and no upload: open a GLB, then "Créer les niveaux 50 %, 25 % et 10 %". Each level is reduced from the original, checked with the page's own structural checks, shown in the 3D view on demand and saved as `lodN.glb`, with a JSON manifest (requested and actual ratios, triangle counts, sizes, SHA-256, status `generated-not-certified`).

Method: edge collapse ordered by quadric error. Every kept vertex is a source vertex, unchanged — positions, normals and UVs are never blended or invented — and images are copied byte for byte with materials, nodes and scenes. A UV seam is collapsed on both sides together so a closed surface stays closed; open borders only slide along themselves; a collapse that would flip a triangle or pinch the surface is refused.

A collapse is refused once its estimated error passes 1 % of the model's largest dimension, so the reduction stops before it deforms the model: the ratio reached can stay above the ratio asked for, the page says so, and it does not offer a lighter level that would be no lighter. The estimate comes from the quadrics; the manifest records it as `estimated_error`.

Measured on six public sample models (Khronos glTF-Sample-Assets: DamagedHelmet, Lantern, Duck, AntiqueCamera, Corset, WaterBottle) at 50 %, 25 % and 10 %: the real distance from the original surface to the reduced one stayed under 3.1 % of the largest dimension in every case, up to five times the estimate. Before this bound existed the same measure reached 21 %, with visible holes. Levels reached at "10 %" ranged from 10 % to 27 % of the triangles.

Limits, different from the Blender route:

- The error measure is geometric only. Texture detail can shift between the remaining vertices, more visibly at 10 % than at 50 %. Compare each level by eye.
- Vertices where more than two UV islands meet are never removed. A mesh cut into many small islands may stop above the requested ratio; the page then shows the ratio really reached.
- Only positions, normals and UV sets 0 and 1 are written. Tangents, vertex colours and other attributes are dropped.
- Rigged, animated and morph-target models are refused. Files above 400 000 triangles are sent to the Blender command.
- Automated tests use synthetic meshes (`tests/test_page_lod.py`). The sample-model measurements above were made by hand and are not in CI. No generated model has been tried, and nothing here is a visual certification.

