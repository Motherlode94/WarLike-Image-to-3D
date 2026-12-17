import http.client
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from support import png, textured_glb
from warlike_i3d import web
from warlike_i3d.triposr import validate_glb

class Workspace:
    """The real server on a free loopback port, with the inference runner replaced."""
    def __init__(self, test, runner):
        self.folder = tempfile.TemporaryDirectory()
        test.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.server = web.create_server(self.root, self.root, self.root / "out", 0, runner=runner)
        self.port = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        test.addCleanup(self.close)

    def close(self):
        self.server.stop_jobs()
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path, body=None, *, token=True, origin=True, **headers):
        if token:
            headers.setdefault("X-W3D-Token", self.server.token)
        if origin and method == "POST":
            headers.setdefault("Origin", self.server.origin)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
        finally:
            connection.close()
        if response.getheader("Content-Type") == "application/json":
            data = json.loads(data)
        return response.status, data, response

    def generate(self, body=None, **headers):
        options = {"X-Image-Extension": ".png", "X-Device": "cpu", **headers}
        return self.request("POST", "/api/generate", png() if body is None else body, **options)

    def jobs(self):
        return self.request("GET", "/api/jobs")[1]["jobs"]

    def wait(self, state):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            jobs = self.jobs()
            if jobs and jobs[-1]["state"] == state and not jobs[-1]["active"]:
                return jobs[-1]
            time.sleep(.02)
        raise AssertionError(f"job never reached {state}: {self.jobs()}")

def instant(image, workspace, upstream, weights, *, on_process=None, **options):
    workspace.mkdir()
    (workspace / "mesh.glb").write_bytes(textured_glb())
    return {**validate_glb(workspace / "mesh.glb"), "provider": "test-double", **options}

def sleeper(image, workspace, upstream, weights, *, on_process=None, **options):
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        on_process(process)
        code = process.wait(timeout=30)
    finally:
        process.kill()
        process.wait()
    raise subprocess.CalledProcessError(code, "worker")

class WebTests(unittest.TestCase):
    def test_pages_are_served_only_to_the_loopback_host(self):
        site = Workspace(self, instant)
        status, body, response = site.request("GET", "/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(b"W3D", body)
        self.assertEqual(body, (Path(web.__file__).parent / "ui" / "index.html").read_bytes())
        policy = response.getheader("Content-Security-Policy")
        self.assertRegex(policy, r"^default-src 'none'; script-src 'sha256-[^' ]+'; style-src 'sha256-[^' ]+'; ")
        self.assertTrue(policy.endswith("frame-ancestors 'none'"))
        self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(site.request("GET", "/index.html", token=False)[1], body)
        # Everything is in that one file: there is nothing else to fetch.
        for path in ("/app.js", "/style.css", "/favicon.ico"):
            self.assertEqual(site.request("GET", path, token=False)[0], 404)
        # A page reaching the server through another name (DNS rebinding) is refused.
        self.assertEqual(site.request("GET", "/", Host=f"evil.example:{site.port}")[0], 403)
        self.assertEqual(site.request("GET", "/api/jobs", Host=f"evil.example:{site.port}")[0], 403)
        self.assertEqual(site.request("GET", "/../web.py", token=False)[0], 404)

    def test_every_api_call_needs_the_session_key(self):
        site = Workspace(self, instant)
        self.assertEqual(site.request("GET", "/api/jobs", token=False)[0], 403)
        self.assertEqual(site.request("GET", "/api/jobs", **{"X-W3D-Token": "guess"})[0], 403)
        self.assertEqual(site.request("GET", "/api/session", token=False)[0], 403)
        self.assertEqual(site.request("GET", "/api/session")[0], 404)
        self.assertEqual(site.request("GET", "/api/jobs")[0], 200)
        self.assertEqual(site.generate(token=False)[0], 403)
        self.assertEqual(site.generate(origin=False)[0], 403)
        self.assertEqual(site.generate(Origin="https://evil.example")[0], 403)
        self.assertEqual(site.jobs(), [])
        # The key is handed over in the start-up address only, as a fragment.
        self.assertEqual(site.server.address, f"http://127.0.0.1:{site.port}/#token={site.server.token}")

    def test_generation_serves_the_validated_result(self):
        site = Workspace(self, instant)
        status, body, _ = site.generate(**{"X-Resolution": "256", "X-Texture": "2048"})
        self.assertEqual(status, 202)
        job = site.wait("completed")
        self.assertEqual(job["id"], body["id"])
        self.assertEqual((job["evidence"]["resolution"], job["evidence"]["texture"], job["evidence"]["device"]), (256, 2048, "cpu"))
        self.assertEqual((site.root / "out" / job["id"] / "source.png").read_bytes(), png())
        mesh = f"/api/jobs/{job['id']}/mesh.glb"
        status, data, response = site.request("GET", mesh)
        self.assertEqual((status, data, response.getheader("Content-Type")), (200, textured_glb(), "model/gltf-binary"))
        self.assertEqual(site.request("GET", mesh, token=False)[0], 403)
        self.assertEqual(site.request("GET", "/api/jobs/unknown/mesh.glb")[0], 404)
        self.assertEqual(site.request("GET", "/api/jobs/..%2F..%2Fsecret/mesh.glb")[0], 404)

    def test_bad_uploads_create_no_job_and_no_file(self):
        site = Workspace(self, instant)
        cases = [({"body": b"#!/bin/sh\n"}, "Not a PNG"), ({"X-Image-Extension": ".jpg"}, "does not match"),
                 ({"X-Image-Extension": ".exe"}, "Invalid image or options"), ({"X-Device": "cuda:7"}, "Invalid image or options"),
                 ({"X-Resolution": "512"}, "Invalid image or options"), ({"X-Texture": "abc"}, "invalid literal"),
                 ({"body": b""}, "Invalid image or options")]
        for options, message in cases:
            status, body, _ = site.generate(**options)
            self.assertEqual(status, 400, options)
            self.assertIn(message, body["error"])
        self.assertEqual(site.jobs(), [])
        self.assertEqual(list((site.root / "out").iterdir()), [])

    def test_stalled_upload_does_not_take_the_generation_slot(self):
        site = Workspace(self, instant)
        stalled = socket.create_connection(("127.0.0.1", site.port))
        self.addCleanup(stalled.close)
        head = (f"POST /api/generate HTTP/1.1\r\nHost: 127.0.0.1:{site.port}\r\nOrigin: {site.server.origin}\r\n"
                f"X-W3D-Token: {site.server.token}\r\nX-Image-Extension: .png\r\nX-Device: cpu\r\nContent-Length: 5000\r\n\r\n")
        stalled.sendall(head.encode() + png()[:10])
        time.sleep(.2)
        self.assertEqual(site.jobs(), [])
        self.assertEqual(site.generate()[0], 202)
        site.wait("completed")

    def test_one_generation_at_a_time_and_cancel_stops_the_worker(self):
        started = []
        def runner(*args, on_process=None, **options):
            return sleeper(*args, on_process=lambda process: (started.append(process), on_process(process)), **options)
        site = Workspace(self, runner)
        status, body, _ = site.generate()
        self.assertEqual(status, 202)
        deadline = time.monotonic() + 10
        while not started and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertEqual(site.generate()[0], 409)
        self.assertEqual(site.request("POST", "/api/cancel/" + body["id"], token=False)[0], 403)
        self.assertEqual(site.request("POST", "/api/cancel/" + body["id"])[0], 200)
        job = site.wait("cancelled")
        self.assertNotIn("error", job)
        self.assertIsNotNone(started[0].poll(), "the worker process must be gone")
        self.assertEqual(site.request("POST", "/api/cancel/" + body["id"])[0], 409)
        # The slot is free again.
        self.assertEqual(site.generate()[0], 202)
        site.request("POST", "/api/cancel/" + site.jobs()[-1]["id"])

    def test_failures_are_reported_without_a_result(self):
        def failing(image, workspace, *args, **options):
            raise subprocess.CalledProcessError(1, ["python", "/private/path/worker.py"])
        site = Workspace(self, failing)
        site.generate()
        job = site.wait("failed")
        self.assertEqual(job["error"], "Inference failed; inspect local inference.log")
        self.assertEqual(site.request("GET", f"/api/jobs/{job['id']}/mesh.glb")[0], 404)
        def refusing(image, workspace, *args, **options):
            raise ValueError("Unexpected upstream revision")
        site = Workspace(self, refusing)
        site.generate()
        self.assertEqual(site.wait("failed")["error"], "Unexpected upstream revision")
