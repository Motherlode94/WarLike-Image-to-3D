"""Experimental, explicitly opted-in local Stable Fast 3D adapter."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from .triposr import validate_glb

REVISION = "ff21fc491b4dc5314bf6734c7c0dabd86b5f5bb2"

def generate(image, workspace, upstream, weights, *, accept_license=False, device="cuda:0", texture=1024, remesh="none", python=sys.executable, timeout=1800):
    if not accept_license:
        raise ValueError("Review and accept the Stability AI Community License before use")
    image, workspace, upstream, weights = [Path(p).resolve() for p in (image, workspace, upstream, weights)]
    if not image.is_file() or image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("Expected local image")
    if image.stat().st_size > 20*1024*1024:
        raise ValueError("Image exceeds 20 MiB")
    if device not in ("cuda:0", "cpu") or texture not in (512,1024,2048) or remesh not in ("none","triangle","quad"):
        raise ValueError("Invalid generation settings")
    for name in ("config.yaml","model.safetensors"):
        if not (weights/name).is_file():
            raise ValueError("Install official local model files first")
    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REVISION:
        raise ValueError("Unexpected upstream revision")
    if subprocess.check_output(["git","-C",str(upstream),"status","--porcelain","--untracked-files=no"],text=True).strip():
        raise ValueError("Modified upstream tracked files")
    workspace.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PYTHONPATH=str(upstream))
    if device=="cpu":
        env["SF3D_USE_CPU"]="1"
    else:
        env.pop("SF3D_USE_CPU",None)
    started=time.monotonic()
    with (workspace/"inference.log").open("w") as log:
        subprocess.run([python,str(Path(__file__).with_name("sf3d_worker.py")),str(image),str(weights),str(workspace/"mesh.glb"),device,str(texture),remesh],cwd=upstream,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=timeout)
    evidence=validate_glb(workspace/"mesh.glb")
    evidence.update(provider="stable-fast-3d",revision=REVISION,device_requested=device,texture=texture,remesh=remesh,seconds=time.monotonic()-started,license="Stability AI Community License or applicable enterprise agreement")
    for key,path in (("source_sha256",image),("weights_sha256",weights/"model.safetensors"),("config_sha256",weights/"config.yaml")):
        with path.open("rb") as stream:
            evidence[key]=hashlib.file_digest(stream,"sha256").hexdigest()
    (workspace/"manifest.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
    return evidence
