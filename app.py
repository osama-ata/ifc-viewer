"""Compatibility launcher for the Flask IFC web app."""

import importlib.util
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
MODULE_PATH = ROOT_DIR / "src" / "ifc_viewer" / "flask_app.py"

spec = importlib.util.spec_from_file_location("ifc_viewer_flask_app", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(module)
main = module.main


if __name__ == "__main__":
    main()
