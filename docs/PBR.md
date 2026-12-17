# I3D.07 — GLB PBR inspection

Use Python 3.11+ with no inference or Blender dependencies:
```sh
python -m warlike_i3d materials input.glb --output outputs/maps
```
Without --output, inspection is read-only. With --output, embedded PNG, JPEG and WebP files are copied byte for byte into a new directory with a JSON material manifest. The source GLB is never rewritten. Texture references, factors, alpha modes, texture-coordinate sets, missing UV attributes, required extensions and SHA-256 are reported. Packed metallic/roughness maps remain packed (G roughness, B metallic); no invented normal or AO maps. Unsupported image formats, external references, invalid indexes and out-of-bounds image views fail explicitly. This is not a full glTF validator or image decoder. Texture painting, PBR editing, rendered preview, material bake and visual certification remain open. CPU CI tests synthetic fixtures only and does not certify inference.
