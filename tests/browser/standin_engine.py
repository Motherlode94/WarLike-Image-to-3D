"""The real local workspace server with inference replaced by a stand-in, for interface checks only.

The stand-in copies a fixture GLB instead of running a model, and says so in its evidence.
It is never used outside tests and proves nothing about any model.

    python tests/browser/standin_engine.py FIXTURE.glb OUTPUT_DIRECTORY   # prints the address to open
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from warlike_i3d import web  # noqa: E402
from warlike_i3d.triposr import validate_glb  # noqa: E402

def main(fixture, output):
    fixture, output = Path(fixture), Path(output)
    def runner(image, workspace, upstream, weights, *, on_process=None, **options):
        time.sleep(0.5)
        workspace.mkdir()
        (workspace / "mesh.glb").write_bytes(fixture.read_bytes())
        return {**validate_glb(workspace / "mesh.glb"), "provider": "test-double", **options}
    server = web.create_server(output, output, output / "jobs", 0, runner=runner)
    print(server.address, flush=True)
    server.serve_forever()

if __name__ == "__main__":
    main(*sys.argv[1:3])
