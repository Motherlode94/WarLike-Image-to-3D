"""Loopback-only local workspace. No remote service or automatic model download."""
import argparse
import hmac
import json
import secrets
import subprocess
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from .images import EXTENSIONS, MAX_BYTES, check_image
from .triposr import generate

UI = Path(__file__).with_name("ui")
UPLOAD_TIMEOUT = 30
CSP = "default-src 'self'; img-src 'self' blob: data:; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'"

def create_server(upstream, weights, output, port=8765, *, runner=generate, token=None):
    """Build the workspace server without starting it.

    `runner` has the signature of triposr.generate; tests replace it, the workspace
    never does. The session token is only ever given out in the address printed at
    start-up: every /api/ request must send it back.
    """
    root = Path(output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    jobs = {}
    lock = threading.Lock()
    token = token or secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        # Applied to the connection socket: a stalled upload is dropped instead of holding a thread.
        timeout = UPLOAD_TIMEOUT

        def log_message(self, format, *args):
            pass

        def reply(self, status, data, mime="application/json"):
            if isinstance(data, dict):
                data = json.dumps(data).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", CSP)
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                self.close_connection = True

        def trusted(self):
            return self.headers.get("Host") == f"127.0.0.1:{server.server_address[1]}"

        def authorised(self):
            return hmac.compare_digest(self.headers.get("X-W3D-Token", "").encode(), token.encode())

        def do_GET(self):
            if not self.trusted():
                return self.reply(403, {"error":"Invalid host"})
            path = urlsplit(self.path).path
            if path in ("/", "/app.js", "/style.css"):
                name = "index.html" if path == "/" else path[1:]
                return self.reply(200, (UI/name).read_bytes(), {"index.html":"text/html; charset=utf-8","app.js":"text/javascript","style.css":"text/css"}[name])
            if not path.startswith("/api/"):
                return self.reply(404, {"error":"Not found"})
            if not self.authorised():
                return self.reply(403, {"error":"Invalid local session"})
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

        def busy(self):
            return any(j["active"] for j in jobs.values())

        def do_POST(self):
            if not self.trusted() or self.headers.get("Origin") != server.origin or not self.authorised():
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
                if not 0<size<=MAX_BYTES or ext not in EXTENSIONS or device not in ("cuda:0","cpu") or resolution not in (128,256) or texture not in (512,1024,2048):
                    raise ValueError("Invalid image or options")
            except ValueError as exc:
                self.close_connection = True
                return self.reply(400, {"error":str(exc)})
            with lock:
                if self.busy():
                    self.close_connection = True
                    return self.reply(409, {"error":"One generation at a time"})
            # The image is received and checked before any job exists, so an upload that
            # stalls or is not an image never occupies the single generation slot.
            try:
                raw=self.rfile.read(size)
                if len(raw)!=size:
                    raise ValueError("Incomplete upload")
                check_image(raw,ext)
            except (OSError,ValueError) as exc:
                self.close_connection = True
                return self.reply(400, {"error":str(exc) if isinstance(exc,ValueError) else "Image import failed"})
            with lock:
                if self.busy():
                    return self.reply(409, {"error":"One generation at a time"})
                key=uuid.uuid4().hex
                jobs[key]={"id":key,"state":"queued","active":True,"device":device}
            folder=root/key
            try:
                folder.mkdir()
                image=folder/("source"+ext)
                image.write_bytes(raw)
            except OSError:
                with lock:
                    jobs[key].update(state="failed",active=False,error="Image import failed")
                return self.reply(500, {"error":"Image import failed"})

            def register(process):
                # Called by the runner as soon as the worker exists. Terminating the worker
                # itself stops inference; a job cancelled while queued never starts it.
                with lock:
                    if jobs[key]["state"]=="cancelled":
                        process.terminate()
                    else:
                        jobs[key]["process"]=process

            def run():
                try:
                    with lock:
                        if jobs[key]["state"]=="cancelled":
                            return
                        jobs[key]["state"]="running"
                    evidence=runner(image,folder/"result",upstream,weights,device=device,resolution=resolution,texture=texture,on_process=register)
                    with lock:
                        if jobs[key]["state"]!="cancelled":
                            jobs[key].update(state="completed",evidence=evidence)
                except Exception as exc:
                    if isinstance(exc,subprocess.TimeoutExpired):
                        error="Inference timeout"
                    elif isinstance(exc,subprocess.CalledProcessError):
                        error="Inference failed; inspect local inference.log"
                    else:
                        error=str(exc)
                    with lock:
                        if jobs[key]["state"]!="cancelled":
                            jobs[key].update(state="failed",error=error)
                finally:
                    with lock:
                        jobs[key].pop("process",None)
                        jobs[key]["active"]=False
            threading.Thread(target=run,daemon=True).start()
            return self.reply(202, {"id":key})

    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.daemon_threads=True
    server.origin=f"http://127.0.0.1:{server.server_address[1]}"
    # The token travels in the fragment: browsers never send it to a server or in a Referer.
    server.address=f"{server.origin}/#token={token}"
    server.token=token

    def stop_jobs():
        with lock:
            for job in jobs.values():
                if job.get("process"):
                    job["process"].terminate()
    server.stop_jobs=stop_jobs
    return server

def serve(upstream, weights, output, port=8765):
    server=create_server(upstream,weights,output,port)
    print(f"W3D local workspace — open this address (it carries this session's key):\n{server.address}",flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop_jobs()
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
