"""Local-only adapter for the pinned upstream TripoSR CLI."""
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from .images import check_image_file
from .materials import image_bytes, item, read_glb

REVISION = "107cefdc244c39106fa830359024f6a2f1c78871"

def _positions(doc, binary, index):
    accessor = item(doc.get("accessors", []), index, "POSITION accessor")
    count = accessor.get("count")
    if accessor.get("componentType") != 5126 or accessor.get("type") != "VEC3" or type(count) is not int or count < 1:
        raise ValueError("Positions must be a non-empty float VEC3 accessor")
    if "sparse" in accessor or "bufferView" not in accessor:
        raise ValueError("Compressed or sparse positions are unsupported")
    view = item(doc.get("bufferViews", []), accessor["bufferView"], "POSITION bufferView")
    stride = view.get("byteStride", 12)
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    if view.get("buffer") != 0 or type(stride) is not int or stride < 12 or type(start) is not int or start < 0:
        raise ValueError("Invalid POSITION bufferView")
    end = start + (count - 1) * stride + 12
    if end > len(binary):
        raise ValueError("Positions outside BIN")
    packed = binary[start:end] if stride == 12 else b"".join(binary[start+i*stride:start+i*stride+12] for i in range(count))
    values = array("f")
    values.frombytes(packed)
    if sys.byteorder == "big":
        values.byteswap()
    if not all(map(math.isfinite, values)):
        raise ValueError("Non-finite vertex positions")
    return values

_INDEX_TYPES = {5121: "B", 5123: "H", 5125: "I"}

def _indices(doc, binary, index, vertices):
    """Check an index accessor against the binary chunk and the vertex count; return its length."""
    accessor = item(doc.get("accessors", []), index, "index accessor")
    count = accessor.get("count")
    if type(count) is not int or count < 3:
        raise ValueError("Empty index buffer")
    code = _INDEX_TYPES.get(accessor.get("componentType"))
    if code is None or accessor.get("type") != "SCALAR":
        raise ValueError("Indices must be unsigned integer scalars")
    if "sparse" in accessor or "bufferView" not in accessor:
        raise ValueError("Compressed or sparse indices are unsupported")
    view = item(doc.get("bufferViews", []), accessor["bufferView"], "index bufferView")
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    values = array(code)
    if view.get("buffer") != 0 or type(start) is not int or start < 0 or start + count * values.itemsize > len(binary):
        raise ValueError("Indices outside BIN")
    values.frombytes(binary[start:start + count * values.itemsize])
    if sys.byteorder == "big":
        values.byteswap()
    if max(values) >= vertices:
        raise ValueError("Index beyond the vertex buffer")
    return count

def validate_glb(path):
    """Structural check of a generated GLB: one self-contained file whose geometry and
    textures are really present in its binary chunk. Not a rendering or quality check."""
    raw, doc, binary = read_glb(path)
    try:
        primitives = [p for mesh in doc.get("meshes", []) for p in mesh.get("primitives", [])]
        if not primitives or not all("POSITION" in p.get("attributes", {}) for p in primitives):
            raise ValueError("No mesh positions")
        vertices = triangles = 0
        low, high = [math.inf] * 3, [-math.inf] * 3
        for primitive in primitives:
            values = _positions(doc, binary, primitive["attributes"]["POSITION"])
            vertices += len(values) // 3
            for axis in range(3):
                low[axis] = min(low[axis], min(values[axis::3]))
                high[axis] = max(high[axis], max(values[axis::3]))
            used = _indices(doc, binary, primitive["indices"], len(values) // 3) if "indices" in primitive else len(values) // 3
            if primitive.get("mode", 4) == 4:
                triangles += used // 3
        if not any(b > a for a, b in zip(low, high)):
            raise ValueError("Degenerate bounds")
        if not doc.get("images") or not doc.get("textures"):
            raise ValueError("No texture atlas")
        for image in doc["images"]:
            image_bytes(doc, binary, image)
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Malformed GLB JSON") from exc
    return {"bytes": len(raw), "primitives": len(primitives), "vertices": vertices, "triangles": triangles,
            "sha256": hashlib.sha256(raw).hexdigest()}

def check_upstream(upstream, weights):
    """Refuse anything but the pinned, unmodified upstream and locally installed weights."""
    if not (weights / "model.ckpt").is_file() or not (weights / "config.yaml").is_file():
        raise ValueError("Install model weights locally first")
    revision = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION:
        raise ValueError("Unexpected upstream revision")
    if subprocess.check_output(["git", "-C", str(upstream), "status", "--porcelain", "--untracked-files=no"], text=True).strip():
        raise ValueError("Upstream tracked files modified")
    return revision

def generate(image, workspace, upstream, weights, *, python=sys.executable, device="cuda:0", resolution=128, texture=1024, timeout=1800, on_process=None):
    """Run the pinned TripoSR worker and write mesh.glb, inference.log and manifest.json.

    `on_process` receives the worker process as soon as it starts, so a caller can
    terminate it; the command line and the web workspace share this one code path.
    """
    image, workspace, upstream, weights = [Path(p).resolve() for p in (image, workspace, upstream, weights)]
    source = check_image_file(image)
    if device not in ("cuda:0", "cpu") or resolution not in (128, 256) or texture not in (512, 1024, 2048):
        raise ValueError("Unsupported device or resolution")
    revision = check_upstream(upstream, weights)
    workspace.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONPATH=str(upstream))
    runner = Path(__file__).with_name("triposr_worker.py")
    command = [python, str(runner), str(image), str(weights), str(workspace / "mesh.glb"), device, str(resolution), str(texture)]
    started = time.monotonic()
    with (workspace / "inference.log").open("w") as log:
        process = subprocess.Popen(command, cwd=upstream, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            if on_process:
                on_process(process)
            code = process.wait(timeout=timeout)
        except BaseException:
            process.kill()
            process.wait()
            raise
    if code:
        raise subprocess.CalledProcessError(code, command)
    evidence = validate_glb(workspace / "mesh.glb")
    with (weights / "model.ckpt").open("rb") as stream:
        weights_digest = hashlib.file_digest(stream, "sha256").hexdigest()
    evidence.update(provider="triposr", revision=revision, seconds=time.monotonic()-started,
                    device_requested=device, resolution=resolution, texture=texture,
                    source_sha256=hashlib.sha256(image.read_bytes()).hexdigest(), source_image=source,
                    weights_sha256=weights_digest)
    (workspace / "manifest.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return evidence
