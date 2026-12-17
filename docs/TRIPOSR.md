# I3D.02 — Experimental local TripoSR

Code pinned to VAST-AI-Research/TripoSR commit 107cefdc244c39106fa830359024f6a2f1c78871 (MIT). Install upstream dependencies in a dedicated environment, including compatible PyTorch/CUDA and torchmcubes. Upstream transitive dependencies are not fully locked or license-audited yet. Obtain the official stabilityai/TripoSR weights and config manually, verify their license and record their hashes. Checkpoint loading can execute code; use only trusted weights. No automatic download, background removal service or remote inference. Local network isolation is recommended for strict offline operation.

Prepare a centered object image with transparent or neutral gray background. Run from W3D root using the upstream Python environment:

```sh
python -m warlike_i3d generate input.png --upstream /path/to/TripoSR --weights /path/to/weights --output outputs/job-001
```

The worker invokes TSR, extracts a mesh, bakes a UV atlas and embeds it with trimesh into GLB. This avoids passing a GLB filename to xatlas's OBJ exporter. CUDA is required by default; CPU requires explicit selection and may be slow. Texture baking requires working OpenGL through ModernGL. The 128/1024 defaults are conservative, not a guarantee of fitting 6GB VRAM.

The source image is checked before anything runs: PNG, JPEG or WEBP content matching its extension, at most 20 MiB and 16 megapixels. `manifest.json` records the source and weights SHA-256, the pinned revision, the requested device and the duration, whether the job came from the command line or the local workspace.

The adapter remains experimental and the catalog stays disabled pending dependency/license review and actual inference. No real GPU or textured GLB has been certified yet. Structural GLB checks are not complete glTF conformance tests. PBR maps, rigging, multi-view and Engine import certification remain separate.
