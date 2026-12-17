"""Non-destructive static GLB optimization using an installed Blender."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

DEFAULT_RATIOS=(1.0,.5,.25,.1,.05)

def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def optimize(source, workspace, *, blender="blender", ratios=DEFAULT_RATIOS, timeout=1800):
    source,workspace=Path(source).resolve(),Path(workspace).resolve()
    ratios=tuple(ratios)
    if not ratios or len(ratios)>8 or ratios[0]!=1 or any(not 0<r<=1 for r in ratios) or any(a<=b for a,b in zip(ratios,ratios[1:])):
        raise ValueError("Ratios must start at 1 and strictly decrease")
    if not source.is_file() or source.suffix.lower()!=".glb":
        raise ValueError("Expected existing GLB")
    executable=shutil.which(blender)
    if not executable:
        raise ValueError("Install Blender and provide its executable path")
    workspace.mkdir(parents=True,exist_ok=False)
    master=workspace/"master.glb"
    shutil.copyfile(source,master)
    original_hash=digest(source)
    with (workspace/"optimization.log").open("w") as log:
        subprocess.run([executable,"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--python",str(Path(__file__).with_name("lod_worker.py")),"--",str(master),str(workspace),json.dumps(ratios)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=timeout)
    evidence=json.loads((workspace/"lod-evidence.json").read_text(encoding="utf-8"))
    if digest(source)!=original_hash or digest(master)!=original_hash:
        raise ValueError("Master changed")
    if len(evidence["levels"])!=len(ratios):
        raise ValueError("Missing LOD")
    for index,level in enumerate(evidence["levels"]):
        path=workspace/f"lod{index}.glb"
        if not path.is_file() or path.stat().st_size<20:
            raise ValueError("Missing GLB")
        level.update(file=path.name,bytes=path.stat().st_size,sha256=digest(path))
    evidence.update(master_sha256=original_hash,master="master.glb",status="generated-not-certified")
    (workspace/"manifest.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
    return evidence
