# WarLike Image-to-3D

Version 0.1.0-alpha.8 — experimental local workspace and TripoSR adapter, no inference backend certified.

Independent image-to-mesh production service for WarLike Modeliser, Asset Stores, Library and Engine. Local inference by default; remote GPU execution is opt-in. No images are sent to external services automatically.

## Quick start

Python 3.11+ (standard library for catalog and structural checks; inference requires the upstream environment).

```sh
python -m unittest discover -s tests -v
python -m warlike_i3d models
```

The catalog lists candidate providers, not installed or working models. I3D.02 provides the experimental TripoSR adapter and structural GLB checks. See [local generation instructions](docs/TRIPOSR.md). Actual GPU inference and output certification are pending. No placeholder mesh counts as a generation result.

## Architecture

Image validation → provider adapter → job workspace → mesh/texture output → GLB validation → explicit export to WarLike applications.

Cloud-hosted UI and coordination are separate from Python/CUDA inference. Model weights stay outside Git. No deployment, paid GPU provisioning or external image transfer without owner approval.

See [roadmap](docs/ROADMAP.md) and [provider catalog](warlike_i3d/catalog.py).

## Local graphical workspace

Run in the configured TripoSR Python environment:

```sh
python -m warlike_i3d.web --upstream /path/to/TripoSR --weights /path/to/weights --output outputs
````

Open http://127.0.0.1:8765/ in your browser. The service listens only on loopback; it is not intended for public deployment. Import a centered image with neutral or transparent background, choose CPU/CUDA, mesh and texture resolution, and start an experimental job. One inference job runs at a time; cancellation terminates the worker. Completed results expose their generated GLB, not a placeholder. The interactive preview samples actual vertex positions (untextured point cloud; not a full scene/texture renderer). The exported GLB includes textures if generation and structural checks succeed. The in-memory task list is session-local; files remain on disk. No real GPU inference or browser certification has yet been performed.

## Stable Fast 3D

An experimental opt-in local CLI adapter is available. See [installation and license requirements](docs/SF3D.md). The web workspace remains TripoSR-only. Actual inference and certification are pending.

## TRELLIS.2

Experimental local CLI on a dedicated Linux GPU host (24 GB-class VRAM). See [requirements, usage and limitations](docs/TRELLIS2.md). No GPU provisioning or remote API; the graphical workspace remains TripoSR-only. All generation backends await actual inference certification.

## Static mesh optimization

Experimental Blender-based LOD generation preserves the original GLB and records measured triangle counts for independently decimated variants. See [LOD instructions and limitations](docs/LOD.md). Visual quality, textures of reduced variants, and actual Blender execution remain uncertified.

## PBR inspection and CPU tests

Inspect GLB material factors, texture bindings and UV references, or extract embedded textures without re-encoding them. See [PBR inspection](docs/PBR.md). CPU-only unit tests run in GitHub Actions on PRs and main pushes; GPU inference, visual material editing and full rendered preview remain uncertified.

## Template-based rigging

Experimental local Blender binding of a static model to an aligned user-supplied skeleton template. See [rigging instructions](docs/RIGGING.md). Automatic anatomy, retargeting and animation generation are not implemented. Real Blender binding and visual quality remain uncertified.
