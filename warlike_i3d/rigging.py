"""Explicit template-based skeleton binding using local Blender."""
import json
from pathlib import Path
import shutil
import subprocess
from .materials import read_glb
from .lod import digest

def bind(source, template, workspace, *, blender="blender", timeout=1800):
    source,template,workspace=map(lambda p:Path(p).resolve(),(source,template,workspace))
    if source==template or any(p.suffix.lower()!=".glb" or not p.is_file() for p in (source,template)):
        raise ValueError("Provide separate existing source and rig template GLBs")
    _,original,_=read_glb(source)
    _,reference,_=read_glb(template)
    if original.get("skins") or original.get("animations") or any(p.get("targets") for m in original.get("meshes",[]) for p in m.get("primitives",[])):
        raise ValueError("Source must be a static mesh without morph targets")
    if len(reference.get("skins",[]))!=1:
        raise ValueError("Template must contain exactly one skin")
    executable=shutil.which(blender)
    if not executable:
        raise ValueError("Install Blender and supply its executable")
    hashes=[digest(source),digest(template)]
    workspace.mkdir(parents=True,exist_ok=False)
    with (workspace/"rigging.log").open("w") as log:
        subprocess.run([executable,"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--python",str(Path(__file__).with_name("rigging_worker.py")),"--",str(source),str(template),str(workspace)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=timeout)
    if hashes!=[digest(source),digest(template)]:
        raise ValueError("Input changed")
    result=workspace/"rigged.glb"
    _,doc,_=read_glb(result)
    if not doc.get("skins") or not any("skin" in n for n in doc.get("nodes",[])):
        raise ValueError("Export does not contain a bound skin")
    evidence=json.loads((workspace/"rig-evidence.json").read_text(encoding="utf-8"))
    evidence.update(source_sha256=hashes[0],template_sha256=hashes[1],output_sha256=digest(result),file=result.name,animation_count=len(doc.get("animations",[])),status="generated-not-certified")
    (workspace/"manifest.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
    return evidence
