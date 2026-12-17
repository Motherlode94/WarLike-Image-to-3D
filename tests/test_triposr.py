import unittest
import tempfile
from pathlib import Path
from warlike_i3d.triposr import validate_glb, generate

class TripoSRTests(unittest.TestCase):
    def test_invalid_glb(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"mesh.glb"
            p.write_bytes(b"not a mesh")
            with self.assertRaises(ValueError):
                validate_glb(p)

    def test_missing_image_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            with self.assertRaises(ValueError):
                generate(p/"missing.png", p/"output", p, p)
            self.assertFalse((p/"output").exists())

import hashlib
import json
import subprocess
from unittest import mock
from support import png, textured_glb
from warlike_i3d import triposr

class FakeWorker:
    """Stands in for the inference process: no model runs in these tests."""
    def __init__(self, command, *, output=textured_glb(), code=0, hang=False, **kwargs):
        self.command, self.kwargs, self.code, self.hang, self.killed = command, kwargs, code, hang, False
        if output is not None:
            Path(command[4]).write_bytes(output)
    def wait(self, timeout=None):
        if self.hang and not self.killed:
            raise subprocess.TimeoutExpired(self.command, timeout)
        return self.code
    def kill(self):
        self.killed = True

class TripoSRPipelineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.image = self.root / "input.png"
        self.image.write_bytes(png(4, 4))
        (self.root / "model.ckpt").write_bytes(b"weights")
        patcher = mock.patch.object(triposr, "check_upstream", return_value=triposr.REVISION)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_with(self, **worker):
        created = []
        def popen(command, **kwargs):
            created.append(FakeWorker(command, **worker, **kwargs))
            return created[-1]
        with mock.patch.object(triposr.subprocess, "Popen", popen):
            try:
                return triposr.generate(self.image, self.root / "out", self.root, self.root, device="cpu", on_process=self.seen.append), created[0]
            except Exception as exc:
                exc.worker = created[0] if created else None
                raise

    seen = None
    def test_manifest_records_provenance(self):
        self.seen = []
        evidence, worker = self.run_with()
        self.assertEqual(self.seen, [worker])
        self.assertEqual(evidence["source_sha256"], hashlib.sha256(png(4, 4)).hexdigest())
        self.assertEqual(evidence["weights_sha256"], hashlib.sha256(b"weights").hexdigest())
        self.assertEqual(evidence["source_image"], {"format": "png", "width": 4, "height": 4})
        self.assertEqual((evidence["provider"], evidence["revision"], evidence["device_requested"]), ("triposr", triposr.REVISION, "cpu"))
        self.assertGreaterEqual(evidence["seconds"], 0)
        self.assertEqual(json.loads((self.root / "out" / "manifest.json").read_text()), evidence)
        self.assertEqual(worker.kwargs["env"]["HF_HUB_OFFLINE"], "1")
        self.assertEqual(worker.kwargs["cwd"], self.root)

    def test_worker_failure_timeout_and_empty_output_leave_no_manifest(self):
        self.seen = []
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_with(code=3)
        self.assertFalse((self.root / "out" / "manifest.json").exists())
        for worker, error in (({"hang": True}, subprocess.TimeoutExpired), ({"output": b"glTF"}, ValueError)):
            self.root.joinpath("out").rename(self.root / f"out-{len(self.seen)}")
            with self.assertRaises(error) as caught:
                self.run_with(**worker)
            self.assertEqual(caught.exception.worker.killed, "hang" in worker)
            self.assertFalse((self.root / "out" / "manifest.json").exists())

    def test_non_image_is_refused_before_anything_runs(self):
        self.seen = []
        self.image.write_bytes(b"fixture")
        with mock.patch.object(triposr.subprocess, "Popen", side_effect=AssertionError("must not start")):
            with self.assertRaisesRegex(ValueError, "Not a PNG"):
                triposr.generate(self.image, self.root / "out", self.root, self.root)
        self.assertFalse((self.root / "out").exists())
