"""Explicit local execution on an operator-managed TRELLIS.2 GPU host."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from .triposr import validate_glb

REVISION = "75fbf0183001ed9876c8dbb35de6b68552ee08bd"
PIPELINES = ("512", "1024", "1024_cascade", "1536_cascade")

def generate(image, workspace, upstream, weights, *, acknowledge_dependencies=False,
             pipeline="512", texture=1024, triangles=100000, seed=42, python=sys.executable, timeout=3600):
    if not acknowledge_dependencies:
        raise ValueError("Review model and dependency licenses before generation")
    if pipeline not in PIPELINES or texture not in (512,1024,2048,4096) or not 1000<=triangles<=1000000 or not 0<=seed<=2147483647:
        raise ValueError("Invalid generation settings")
    image,workspace,upstream,weights=[Path(p).resolve() for p in (image,workspace,upstream,weights)]
    if not image.is_file() or image.suffix.lower() not in (".png",".jpg",".jpeg",".webp") or image.stat().st_size>20*1024*1024:
        raise ValueError("Expected local image up to 20 MiB")
    if not (weights/"pipeline.json").is_file():
        raise ValueError("Install official local model snapshot and auxiliary dependencies")
    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REVISION:
        raise ValueError("Unexpected upstream revision")
    if subprocess.check_output(["git","-C",str(upstream),"status","--porcelain","--untracked-files=no"],text=True).strip():
        raise ValueError("Modified upstream tracked files")
    workspace.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PYTHONPATH=str(upstream))
    started=time.monotonic()
    with (workspace/"inference.log").open("w") as log:
        subprocess.run([python,str(Path(__file__).with_name("trellis2_worker.py")),str(image),str(weights),str(workspace/"mesh.glb"),pipeline,str(texture),str(triangles),str(seed)],cwd=upstream,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=timeout)
    evidence=validate_glb(workspace/"mesh.glb")
    metadata=json.loads((workspace/"gpu.json").read_text(encoding="utf-8"))
    evidence.update(provider="trellis2",revision=REVISION,pipeline=pipeline,texture=texture,decimation_target=triangles,seed=seed,seconds=time.monotonic()-started,gpu=metadata)
    for key,path in (("source_sha256",image),("pipeline_config_sha256",weights/"pipeline.json")):
        with path.open("rb") as stream:
            evidence[key]=hashlib.file_digest(stream,"sha256").hexdigest()
    (workspace/"manifest.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
    return evidence
