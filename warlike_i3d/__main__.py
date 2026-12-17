import argparse
import json
from .catalog import model_catalog
from . import __version__

def main():
    parser = argparse.ArgumentParser(prog="warlike-i3d")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("models")
    generation = commands.add_parser("generate", help="Experimental local TripoSR adapter")
    generation.add_argument("image")
    for option in ("upstream", "weights", "output"):
        generation.add_argument("--"+option, required=True)
    generation.add_argument("--device", default="cuda:0")
    generation.add_argument("--resolution", type=int, choices=[128,256], default=128)
    generation.add_argument("--texture", type=int, choices=[512,1024,2048], default=1024)
    sf3d = commands.add_parser("generate-sf3d", help="Experimental local Stable Fast 3D")
    sf3d.add_argument("image")
    for option in ("upstream", "weights", "output"):
        sf3d.add_argument("--"+option, required=True)
    sf3d.add_argument("--accept-license", action="store_true")
    sf3d.add_argument("--device", choices=["cuda:0","cpu"], default="cuda:0")
    sf3d.add_argument("--texture", type=int, choices=[512,1024,2048], default=1024)
    sf3d.add_argument("--remesh", choices=["none","triangle","quad"], default="none")
    trellis = commands.add_parser("generate-trellis2", help="Experimental TRELLIS.2 on dedicated GPU host")
    trellis.add_argument("image")
    for option in ("upstream", "weights", "output"):
        trellis.add_argument("--"+option, required=True)
    trellis.add_argument("--acknowledge-dependencies", action="store_true")
    trellis.add_argument("--pipeline", choices=["512","1024","1024_cascade","1536_cascade"], default="512")
    trellis.add_argument("--texture", type=int, choices=[512,1024,2048,4096], default=1024)
    trellis.add_argument("--triangles", type=int, default=100000)
    trellis.add_argument("--seed", type=int, default=42)
    lod = commands.add_parser("optimize", help="Generate static mesh LODs using Blender")
    lod.add_argument("source")
    lod.add_argument("--output", required=True)
    lod.add_argument("--blender", default="blender")
    lod.add_argument("--ratios", nargs="+", type=float, default=[1,.5,.25,.1,.05])
    materials = commands.add_parser("materials", help="Inspect GLB PBR materials and optionally extract original textures")
    materials.add_argument("source")
    materials.add_argument("--output")
    rig = commands.add_parser("rig", help="Bind an aligned static GLB to an explicit rig template")
    rig.add_argument("source")
    rig.add_argument("--template", required=True)
    rig.add_argument("--output", required=True)
    rig.add_argument("--blender", default="blender")
    args = parser.parse_args()
    if args.command == "models":
        result = model_catalog()
    elif args.command == "materials":
        from .materials import inspect
        result = inspect(args.source, args.output)
    elif args.command == "rig":
        from .rigging import bind
        result = bind(args.source, args.template, args.output, blender=args.blender)
    elif args.command == "optimize":
        from .lod import optimize
        result = optimize(args.source, args.output, blender=args.blender, ratios=args.ratios)
    elif args.command == "generate-sf3d":
        from .sf3d import generate
        result = generate(args.image, args.output, args.upstream, args.weights, accept_license=args.accept_license,
                          device=args.device, texture=args.texture, remesh=args.remesh)
    elif args.command == "generate-trellis2":
        from .trellis2 import generate
        result = generate(args.image, args.output, args.upstream, args.weights,
                          acknowledge_dependencies=args.acknowledge_dependencies,
                          pipeline=args.pipeline, texture=args.texture, triangles=args.triangles, seed=args.seed)
    else:
        from .triposr import generate
        result = generate(args.image, args.output, args.upstream, args.weights, device=args.device,
                          resolution=args.resolution, texture=args.texture)
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
