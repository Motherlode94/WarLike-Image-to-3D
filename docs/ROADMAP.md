# Image-to-3D roadmap

- I3D.01 Foundation: provider contract, catalog, CLI, smoke tests.
- I3D.02 TripoSR: pin upstream revision, validate image decoding, local CUDA inference, textured GLB, real device measurements.
- I3D.03 UI: upload, job state, cancel, preview, export.
- I3D.04 Stable Fast 3D: license review before integration.
- I3D.05 TRELLIS.2: opt-in remote GPU, cost limits, revision pinning.
- I3D.06 Mesh cleanup and LOD.
- I3D.07 UV and PBR materials.
- I3D.08 Rigging and animation (separate pipeline).
- I3D.09 Modeliser.
- I3D.10 Asset Stores and Library.
- I3D.11 Engine import, Play and Export certification.
- I3D.12 Batch generation, offline and remote workflows.
- I3D.13 Text to image as an optional source (planned): a prompt produces the source image, which then follows the same image checks. The page shows the option disabled and marked "coming soon"; no provider is chosen, integrated or licensed yet.

Acceptance: never report generated geometry unless a real provider ran successfully; validate GLB contents, textures, bounds and finite vertices before publishing. Preserve provenance, model license and revision. No automatic external upload. No changes to Engine while its performance certification remains open.
