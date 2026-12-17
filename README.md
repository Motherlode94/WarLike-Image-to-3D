# WarLike Image-to-3D

Version 0.1.0-alpha.13 — experimental local workspace and TripoSR adapter, no inference backend certified.

Independent image-to-mesh production service for WarLike Modeliser, Asset Stores, Library and Engine. Local inference by default; remote GPU execution is opt-in. No images are sent to external services automatically.

## Quick start

Open [index.html](index.html) in a browser for the tools that need nothing installed. For the rest: Python 3.11+ (standard library for catalog and structural checks; inference requires the upstream environment).

```sh
python -m unittest discover -s tests -v
python -m warlike_i3d models
```

The page is also driven in a real browser (needs Node.js and Playwright's Chromium):

```sh
npm install --no-save playwright && npx playwright install chromium
node tests/browser/page.mjs
```

It opens `index.html` as a published file, from disk and through the local engine, and counts the colours actually drawn in the 3D view: each material map, the displays, face culling, the levels of detail, the fallback without WebGL 2, and the Content-Security-Policy. Inference is replaced by a stand-in that copies a fixture, so this proves the interface and nothing about any model. CI runs it on every pull request, with a software renderer.

Optional: `pip install .` adds the `warlike-i3d` command (no dependency is installed). CI runs the tests on Python 3.11 to 3.13 and `ruff check .` for undefined names and unused imports.

The catalog lists candidate providers, not installed or working models. I3D.02 provides the experimental TripoSR adapter and structural GLB checks. See [local generation instructions](docs/TRIPOSR.md). Actual GPU inference and output certification are pending. No placeholder mesh counts as a generation result.

## Architecture

Image validation → provider adapter → job workspace → mesh/texture output → GLB validation → explicit export to WarLike applications.

Cloud-hosted UI and coordination are separate from Python/CUDA inference. Model weights stay outside Git. No deployment, paid GPU provisioning or external image transfer without owner approval.

See [roadmap](docs/ROADMAP.md) and [provider catalog](warlike_i3d/catalog.py).

## One page: index.html

The whole interface is the single file [index.html](index.html): markup, style and code, with no other file to load. It works three ways:

- **Published as a static site** (Cloudflare Pages serves the repository root) or **opened from disk**: check a source image, open or drop a GLB to check its structure, view it in 3D, list its PBR materials, save its embedded textures, save the inspection report as JSON, and make reduced levels of detail without Blender. Everything runs in the browser; no file is uploaded.
- **Served by the local engine** (below): the same page, plus generation.

Generation is never available on the published page: it needs the local engine. A "text to image" source is shown disabled and marked as coming soon: it does nothing yet (see the [roadmap](docs/ROADMAP.md)). The in-browser checks follow the same rules as the Python ones, and `tests/test_page.py` runs both on the same files and compares the verdicts (needs Node.js).

The 3D view draws the file's own triangles with its scene transforms (WebGL 2; a cloud of the real vertices where WebGL 2 is missing). Four displays: rendering, base colour, shape, points. The rendering applies the glTF metallic-roughness material: base colour, metallic and roughness, normal, occlusion and emissive maps with their factors, alpha mask, UV sets 0 and 1, colour maps read as sRGB, the file's texture wrap and filter settings, and hidden back faces for single-sided materials. It is lit by two fixed lights and a fixed sky/ground ambient, so it is a preview, not what an engine will show: no environment reflections or image-based lighting, no alpha blending (drawn opaque), no material extensions, texture transforms, skins or animations (rigged models are shown in their rest pose).

The checks, the view and the levels of detail were tried on 20 public glTF sample models (Khronos glTF-Sample-Assets, not stored here): the page and the Python checks agree on every one, and all render without error. That is a test on real files, not on generated models, and not a certification.

The page reports a material whose factors are out of range the same way `warlike-i3d materials` refuses it.

The page allows only its own script and style, by SHA-256, in a Content-Security-Policy it carries itself. After editing it, run `python scripts/seal_page.py`: it refreshes the two hashes and the copy shipped in the package (`warlike_i3d/ui/index.html`). CI fails if this was forgotten.

## Local graphical workspace

Run in the configured TripoSR Python environment:

```sh
python -m warlike_i3d.web --upstream /path/to/TripoSR --weights /path/to/weights --output outputs
````

Open the address printed at start-up, of the form `http://127.0.0.1:8765/#token=…`. It carries this session's key: the workspace keeps it for the tab and every `/api/` request must send it, so another local account cannot list jobs or download results by guessing the port. The service listens only on loopback; it is not intended for public deployment. Import a centered image with neutral or transparent background, choose CPU/CUDA, mesh and texture resolution, and start an experimental job. One inference job runs at a time; cancellation terminates the worker. An uploaded file is checked before a job is created: its content must be a PNG, JPEG or WEBP matching its extension, at most 20 MiB and 16 megapixels (header inspection, not pixel decoding). The workspace runs the same code path as `warlike-i3d generate`, so its manifest records the same provenance (source and weights hashes, revision, duration). Completed results expose their generated GLB, not a placeholder. The interactive preview renders the generated triangles with their material maps (see above for its limits). The exported GLB includes textures if generation and structural checks succeed. The in-memory task list is session-local; files remain on disk. No real GPU inference or browser certification has yet been performed.

## Structural GLB checks

A generated GLB is accepted only if it is one self-contained file (JSON and BIN chunks, no external URI) whose positions are float VEC3 data really present in the binary chunk, finite and not degenerate, whose indices are unsigned integers that stay inside the binary chunk and the vertex buffer, with at least one embedded texture whose bytes match its declared format. The same reader serves PBR inspection and rigging, so a result that passes can be opened by them. This is still not glTF conformance, rendering or quality certification; Draco-compressed or sparse positions are refused.

## Stable Fast 3D

An experimental opt-in local CLI adapter is available. See [installation and license requirements](docs/SF3D.md). The web workspace remains TripoSR-only. Actual inference and certification are pending.

## TRELLIS.2

Experimental local CLI on a dedicated Linux GPU host (24 GB-class VRAM). See [requirements, usage and limitations](docs/TRELLIS2.md). No GPU provisioning or remote API; the graphical workspace remains TripoSR-only. All generation backends await actual inference certification.

## Static mesh optimization

Two experimental routes, neither certified: in the page (no install, see [LOD in the browser](docs/LOD.md#in-the-browser)) or with Blender from the command line.

Experimental Blender-based LOD generation preserves the original GLB and records measured triangle counts for independently decimated variants. See [LOD instructions and limitations](docs/LOD.md). Visual quality, textures of reduced variants, and actual Blender execution remain uncertified.

## PBR inspection and CPU tests

Inspect GLB material factors, texture bindings and UV references, or extract embedded textures without re-encoding them. See [PBR inspection](docs/PBR.md). CPU-only unit tests run in GitHub Actions on PRs and main pushes; GPU inference, visual material editing and full rendered preview remain uncertified.

## Template-based rigging

Experimental local Blender binding of a static model to an aligned user-supplied skeleton template. See [rigging instructions](docs/RIGGING.md). Automatic anatomy, retargeting and animation generation are not implemented. Real Blender binding and visual quality remain uncertified.
