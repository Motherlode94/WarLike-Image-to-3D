"""Loopback-only local workspace. No remote service or automatic model download."""
import argparse
import json
import secrets
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from .triposr import validate_glb

MAX_IMAGE = 20 * 1024 * 1024
UI = Path(__file__).with_name("ui")

def serve(upstream, weights, output, port=8765):
    root = Path(output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    jobs = {}
    lock = threading.Lock()
    token = secrets.token_urlsafe(32)
    origin = f"http://127.0.0.1:{port}"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data, mime="application/json"):
            if isinstance(data, dict):
                data = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def trusted(self):
            return self.headers.get("Host") == f"127.0.0.1:{port}"

        def do_GET(self):
            if not self.trusted():
                return self.reply(403, {"error":"Invalid host"})
            path = urlsplit(self.path).path
            if path in ("/", "/app.js", "/style.css"):
                name = "index.html" if path == "/" else path[1:]
                return self.reply(200, (UI/name).read_bytes(), {"index.html":"text/html; charset=utf-8","app.js":"text/javascript","style.css":"text/css"}[name])
            if path == "/api/session":
                return self.reply(200, {"token":token})
            if path == "/api/jobs":
                with lock:
                    return self.reply(200, {"jobs":[{k:v for k,v in j.items() if k != "process"} for j in jobs.values()]})
            pieces = path.strip("/").split("/")
            if len(pieces)==4 and pieces[:2]==["api","jobs"] and pieces[3]=="mesh.glb":
                with lock:
                    job = jobs.get(pieces[2])
                    if not job or job["state"]!="completed":
                        return self.reply(404, {"error":"No validated result"})
                return self.reply(200, (root/pieces[2]/"result"/"mesh.glb").read_bytes(), "model/gltf-binary")
            return self.reply(404, {"error":"Not found"})

        def do_POST(self):
            if not self.trusted() or self.headers.get("Origin") != origin or self.headers.get("X-W3D-Token") != token:
                return self.reply(403, {"error":"Invalid local session"})
            path = urlsplit(self.path).path
            if path.startswith("/api/cancel/"):
                key = path.rsplit("/",1)[-1]
                with lock:
                    job = jobs.get(key)
                    if not job or job["state"] not in ("queued","running"):
                        return self.reply(409, {"error":"No active job"})
                    job["state"]="cancelled"
                    if job.get("process"):
                        job["process"].terminate()
                return self.reply(200, {"ok":True})
            if path != "/api/generate":
                return self.reply(404, {"error":"Not found"})
            try:
                size=int(self.headers.get("Content-Length","0"))
                ext=self.headers.get("X-Image-Extension","").lower()
                device=self.headers.get("X-Device","cuda:0")
                resolution=int(self.headers.get("X-Resolution","128"))
                texture=int(self.headers.get("X-Texture","1024"))
                if not 0<size<=MAX_IMAGE or ext not in (".png",".jpg",".jpeg",".webp") or device not in ("cuda:0","cpu") or resolution not in (128,256) or texture not in (512,1024,2048):
                    raise ValueError("Invalid image or options")
            except ValueError as exc:
                return self.reply(400, {"error":str(exc)})
            with lock:
                if any(j["state"] in ("queued","running","cancelled") and j.get("active") for j in jobs.values()):
                    return self.reply(409, {"error":"One generation at a time"})
                key=uuid.uuid4().hex
                jobs[key]={"id":key,"state":"queued","active":True,"device":device}
            folder=root/key
            try:
                raw=self.rfile.read(size)
                if len(raw)!=size:
                    raise ValueError("Incomplete upload")
                folder.mkdir()
                image=folder/("source"+ext)
                image.write_bytes(raw)
            except Exception:
                with lock:
                    jobs[key].update(state="failed",active=False,error="Image import failed")
                return self.reply(400, {"error":"Image import failed"})
            def run():
                try:
                    with lock:
                        if jobs[key]["state"]=="cancelled":
                            return
                        jobs[key]["state"]="running"
                    # Use the worker directly: terminating this process stops inference,
                    # unlike terminating a parent CLI that spawned another worker.
                    from .triposr import REVISION
                    import os
                    if subprocess.check_output(["git","-C",str(upstream),"rev-parse","HEAD"],text=True).strip()!=REVISION:
                        raise ValueError("Unexpected TripoSR revision")
                    if subprocess.check_output(["git","-C",str(upstream),"status","--porcelain","--untracked-files=no"],text=True).strip():
                        raise ValueError("Modified upstream")
                    if not all((weights/name).is_file() for name in ("config.yaml","model.ckpt")):
                        raise ValueError("Missing local weights")
                    result=folder/"result"
                    result.mkdir()
                    env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PYTHONPATH=str(upstream))
                    with (result/"inference.log").open("w") as log:
                        with lock:
                            if jobs[key]["state"]=="cancelled":
                                return
                            proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name("triposr_worker.py")),str(image),str(weights),str(result/"mesh.glb"),device,str(resolution),str(texture)],cwd=upstream,env=env,stdout=log,stderr=subprocess.STDOUT)
                            jobs[key]["process"]=proc
                        try:
                            code=proc.wait(timeout=1800)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
                            raise RuntimeError("Inference timeout")
                    with lock:
                        if jobs[key]["state"]=="cancelled":
                            return
                    if code:
                        raise RuntimeError("Inference failed; inspect local inference.log")
                    evidence=validate_glb(result/"mesh.glb")
                    evidence.update(provider="triposr",revision=REVISION,device_requested=device,resolution=resolution,texture=texture)
                    (result/"manifest.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
                    with lock:
                        if jobs[key]["state"]!="cancelled":
                            jobs[key].update(state="completed",evidence=evidence)
                except Exception as exc:
                    with lock:
                        if jobs[key]["state"]!="cancelled":
                            jobs[key].update(state="failed",error=str(exc))
                finally:
                    with lock:
                        jobs[key].pop("process",None)
                        jobs[key]["active"]=False
            threading.Thread(target=run,daemon=True).start()
            return self.reply(202, {"id":key})

    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    print(f"W3D local workspace: {origin}",flush=True)
    try:
        server.serve_forever()
    finally:
        with lock:
            for job in jobs.values():
                if job.get("process"):
                    job["process"].terminate()
        server.server_close()

def main():
    parser=argparse.ArgumentParser()
    for arg in ("upstream","weights","output"):
        parser.add_argument("--"+arg,type=Path,required=True)
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    serve(args.upstream.resolve(),args.weights.resolve(),args.output,args.port)

if __name__=="__main__":
    main()
