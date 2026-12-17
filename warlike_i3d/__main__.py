import argparse
import json
from .catalog import model_catalog
from . import __version__

def main():
    parser = argparse.ArgumentParser(prog="warlike-i3d")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("command", choices=["models"])
    parser.parse_args()
    print(json.dumps(model_catalog(), indent=2))

if __name__ == "__main__":
    main()
