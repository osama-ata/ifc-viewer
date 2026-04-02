"""Compatibility launcher for the static IFC browser viewer."""

import importlib.util
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT_DIR / "src" / "ifc_viewer" / "static_server.py"

spec = importlib.util.spec_from_file_location("ifc_viewer_static_server", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(module)
main = module.main


if __name__ == "__main__":
    main()
