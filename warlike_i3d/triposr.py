"""Local-only adapter for the pinned upstream TripoSR CLI."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

REVISION = "107cefdc244c39106fa830359024f6a2f1c78871"

def validate_glb(path):
    data = Path(path).read_bytes()
    if len(data) < 20:
        raise ValueError("Truncated GLB")
    magic, version, length = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise ValueError("Invalid GLB header")
    size, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON" or size > len(data)-20:
        raise ValueError("Invalid GLB JSON chunk")
    doc = json.loads(data[20:20+size])
    primitives = [p for mesh in doc.get("meshes", []) for p in mesh.get("primitives", [])]
    if not primitives or not all("POSITION" in p.get("attributes", {}) for p in primitives):
        raise ValueError("No mesh positions")
    if not doc.get("images") or not doc.get("textures"):
        raise ValueError("No texture atlas")
    if any("uri" in b for b in doc.get("buffers", [])) or any("uri" in i for i in doc["images"]):
        raise ValueError("External dependencies in GLB")
    return {"bytes": len(data), "primitives": len(primitives), "sha256": hashlib.sha256(data).hexdigest()}

def generate(image, workspace, upstream, weights, *, python=sys.executable, device="cuda:0", resolution=128, texture=1024, timeout=1800):
    image, workspace, upstream, weights = [Path(p).resolve() for p in (image, workspace, upstream, weights)]
    if not image.is_file() or image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("Expected local PNG, JPEG or WEBP")
    if not (weights / "model.ckpt").is_file() or not (weights / "config.yaml").is_file():
        raise ValueError("Install model weights locally first")
    revision = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION:
        raise ValueError("Unexpected upstream revision")
    if subprocess.check_output(["git", "-C", str(upstream), "status", "--porcelain", "--untracked-files=no"], text=True).strip():
        raise ValueError("Upstream tracked files modified")
    if resolution not in (128, 256) or texture not in (512, 1024, 2048):
        raise ValueError("Unsupported resolution")
    workspace.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONPATH=str(upstream))
    runner = Path(__file__).with_name("triposr_worker.py")
    started = time.monotonic()
    with (workspace / "inference.log").open("w") as log:
        subprocess.run([python, str(runner), str(image), str(weights), str(workspace / "mesh.glb"),
                        device, str(resolution), str(texture)], cwd=upstream, env=env,
                       stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=True)
    evidence = validate_glb(workspace / "mesh.glb")
    evidence.update(provider="triposr", revision=revision, seconds=time.monotonic()-started,
                    device_requested=device, resolution=resolution, texture=texture,
                    source_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                    weights_sha256=hashlib.file_digest((weights / "model.ckpt").open("rb"), "sha256").hexdigest())
    (workspace / "manifest.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return evidence
