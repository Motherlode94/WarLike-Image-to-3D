# WarLike Image-to-3D

Version 0.1.0-alpha.2 — experimental local TripoSR adapter, no inference backend certified.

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
