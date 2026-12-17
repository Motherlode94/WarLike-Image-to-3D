# I3D.05 — TRELLIS.2 experimental GPU adapter

Official source: https://github.com/microsoft/TRELLIS.2
Pinned code: 75fbf0183001ed9876c8dbb35de6b68552ee08bd
Weights: https://huggingface.co/microsoft/TRELLIS.2-4B

The upstream project declares MIT for its code and model, but dependencies have separate terms (including nvdiffrast and nvdiffrec). Complete dependency and weight license review before commercial deployment. Do not treat this adapter as commercial clearance.

Use an operator-managed Linux NVIDIA CUDA machine with at least 24 GB-class VRAM. Upstream documents A100/H100 and CUDA 12.4. Install upstream dependencies in a dedicated environment, pin submodules and dependency revisions, manually acquire model snapshot and auxiliary cached models. Record their revisions and hashes independently; pipeline config hash alone does not establish weight provenance. Network isolation is recommended; offline HF flags are not a firewall. No automatic upload, GPU rental or cloud provisioning.

Prepare a centered transparent PNG, then run in the TRELLIS.2 Python environment from W3D root:

```sh
python -m warlike_i3d generate-trellis2 input.png --upstream /path/to/TRELLIS.2 --weights /path/to/snapshot --output outputs/trellis-001 --acknowledge-dependencies
```

Defaults: 512 pipeline, 1024 texture, 100000 target triangles, seed 42. Higher quality options: 1024, 1024_cascade, 1536_cascade; texture up to 4096. Decimation is a target, not a hard triangle guarantee. Export uses upstream O-Voxel PBR processing with ordinary embedded images requested rather than WebP extension. Alpha is not automatically activated: upstream exports opaque materials by default. Base color, metallic and roughness quality and complete glTF conformance remain to be verified on actual outputs.

GPU metadata is recorded on successful worker completion. No GPU inference or browser import has been certified. This CLI-only adapter does not add a remote execution API or change the TripoSR-only web workspace.
