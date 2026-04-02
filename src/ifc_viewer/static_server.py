"""Simple launcher for the IFC viewer."""

import argparse
import http.server
import socketserver
import webbrowser
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Run the local IFC viewer")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    package_dir = Path(__file__).resolve().parent
    project_root = package_dir.parents[1]
    root = project_root
    html_file = package_dir / "static" / "ifc-viewer.html"
    if not html_file.exists():
        raise SystemExit("src/ifc_viewer/static/ifc-viewer.html not found")

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *handler_args, **handler_kwargs):
            super().__init__(*handler_args, directory=str(root), **handler_kwargs)

        def translate_path(self, path):
            normalized = path.split("?", 1)[0].split("#", 1)[0]
            if normalized in {"/", "/app/ifc-viewer.html", "/ifc-viewer.html"}:
                return str(html_file)
            return super().translate_path(path)

    with socketserver.TCPServer((args.host, args.port), Handler) as httpd:
        url = f"http://{args.host}:{args.port}/app/{html_file.name}"
        print(url)
        if not args.no_browser:
            webbrowser.open(url)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
