# I3D.04 — Stable Fast 3D experimental CLI

Official source: https://github.com/Stability-AI/stable-fast-3d
Pinned source: ff21fc491b4dc5314bf6734c7c0dabd86b5f5bb2
Weights: https://huggingface.co/stabilityai/stable-fast-3d (gated)
License: https://stability.ai/license

Review applicable terms, including commercial eligibility and any registration or attribution obligations. Do not redistribute weights. Download trusted config.yaml and model.safetensors yourself after accepting upstream terms. Dependency licenses and exact weight revision remain to be certified. Use a separate compatible PyTorch environment with upstream native extensions. Windows support is experimental. Upstream reports roughly 6 GB VRAM at default settings; no W3D measurement yet.

Prepare a transparent PNG with a centered isolated object. Automatic background removal is deliberately not included. From W3D root, using the SF3D environment:

```sh
python -m warlike_i3d generate-sf3d input.png --upstream /path/to/stable-fast-3d --weights /path/to/weights --output outputs/sf3d-001 --accept-license --texture 512 --remesh none
```

Device defaults to cuda:0; explicit CPU option is available. BF16 autocast is only selected on supported CUDA hardware, so older GPUs may need more memory. Supported remesh options: none, triangle, quad (GLB output triangulated). The manifest records hashes and structural evidence; it does not certify material quality or exact licensing provenance. No automatic external image transfer; offline environment flags do not replace network isolation.

This is a CLI adapter only. The existing browser workspace stays TripoSR-only. SF3D remains disabled in the certified provider catalog until license/dependency review and actual inference tests succeed.
