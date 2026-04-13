"""FastHTML web application for viewing IFC models."""

from __future__ import annotations

import argparse
from pathlib import Path

from fasthtml.common import (
    Button,
    Div,
    Form,
    H1,
    H2,
    Input,
    Link,
    Main,
    P,
    Script,
    Section,
    Span,
    Strong,
    Title,
    fast_app,
)
from starlette.responses import FileResponse, JSONResponse, Response
import uvicorn

from ifc_viewer.core.parser import IFC_AVAILABLE, load_ifc_bytes, load_ifc_file

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parents[2]
STATIC_DIR = PACKAGE_DIR / "static"
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_MODEL = DATA_DIR / "Building-Architecture.ifc"

app, rt = fast_app(
    title="IFC Viewer",
    pico=True,
    static_path=str(STATIC_DIR),
    hdrs=(
        Link(rel="stylesheet", href="/style.css"),
        Script(src="/viewer.js", type="module"),
    ),
)


def stat_card(label: str, value: str, element_id: str) -> Div:
    return Div(
        Span(label, cls="label"),
        Span(value, id=element_id, cls="value"),
        cls="stat-card",
    )


def build_page() -> Main:
    return Main(
        Div(
            Div(
                H1("IFC Viewer"),
                P("FastHTML-powered BIM explorer with shared Python parsing logic."),
            ),
            Div(
                Button("Load default model", id="load-default-btn", type="button"),
                Button("Fit model", id="fit-btn", type="button", cls="secondary"),
                style="display:flex; gap:.5rem; flex-wrap:wrap;",
            ),
            cls="hero",
        ),
        Div(
            Section(
                Div(
                    H2("Model"),
                    Form(
                        Div(
                            Strong("Open an IFC file"),
                            P(
                                "Upload a local .ifc file or load the bundled sample model.",
                                cls="muted",
                            ),
                            cls="stack",
                        ),
                        Input(type="file", id="file-input", name="file", accept=".ifc"),
                        Div(
                            Button("Upload IFC", id="upload-btn", type="button"),
                            Button(
                                "Reset view",
                                id="reset-btn",
                                type="button",
                                cls="secondary",
                            ),
                            cls="button-row",
                        ),
                        onsubmit="return false;",
                        cls="stack",
                    ),
                    P("No model loaded.", id="status-text", cls="status"),
                    cls="panel-section",
                ),
                Div(
                    H2("Overview"),
                    Div(
                        stat_card("Project", "—", "project-name"),
                        stat_card("Elements", "0", "element-count"),
                        stat_card("Types", "0", "type-count"),
                        stat_card("Selected", "—", "selected-id"),
                        cls="stats-grid",
                    ),
                    cls="panel-section",
                ),
                Div(
                    H2("Spatial tree"),
                    Input(
                        id="tree-search",
                        type="search",
                        placeholder="Filter by name or type",
                    ),
                    Div(
                        Div("Load a model to inspect hierarchy.", cls="muted"),
                        id="tree",
                        cls="tree-list",
                    ),
                    cls="panel-section",
                ),
                cls="panel",
            ),
            Section(
                Div(
                    Div(id="viewer-container"),
                    Div(
                        Span("Left drag: orbit", cls="kbd"),
                        Span("Right drag: pan", cls="kbd"),
                        Span("Wheel: zoom", cls="kbd"),
                        Span("Double-click: select", cls="kbd"),
                        cls="overlay",
                    ),
                    cls="viewer-stage",
                )
            ),
            Section(
                Div(
                    H2("Selection"),
                    Div(
                        "No element selected.",
                        id="selection-summary",
                        cls="selection-card muted",
                    ),
                    cls="panel-section",
                ),
                Div(
                    H2("Properties"),
                    Div(
                        Div("Pick an element to view properties.", cls="muted"),
                        id="props",
                        cls="props-list",
                    ),
                    cls="panel-section",
                ),
                cls="panel",
            ),
            cls="layout-grid",
        ),
        Div(
            id="viewer-data-store",
            cls="hidden-store",
            data_default_endpoint="/api/default-model",
            data_upload_endpoint="/api/upload",
            data_sample_model=str(DEFAULT_MODEL.name),
        ),
        cls="container-fluid app-shell",
    )


@rt("/")
def index():
    return Title("IFC Viewer"), build_page()


@rt("/favicon.ico")
def favicon():
    return Response(status_code=204)


@rt("/data/{filename:path}")
def data_files(filename: str):
    asset_path = DATA_DIR / filename
    if not asset_path.exists():
        return Response("Not found", status_code=404)
    return FileResponse(asset_path)


@rt("/api/health")
def health():
    return JSONResponse(
        {
            "ok": True,
            "ifcAvailable": IFC_AVAILABLE,
            "defaultModelExists": DEFAULT_MODEL.exists(),
            "framework": "FastHTML",
        }
    )


@rt("/api/default-model")
def default_model():
    if not IFC_AVAILABLE:
        return JSONResponse({"error": "ifcopenshell not installed"}, status_code=500)
    if not DEFAULT_MODEL.exists():
        return JSONResponse(
            {"error": f"Default model not found: {DEFAULT_MODEL}"}, status_code=404
        )

    try:
        return JSONResponse(load_ifc_file(DEFAULT_MODEL))
    except Exception as exc:
        return JSONResponse(
            {"error": f"Failed to load default model: {exc}"}, status_code=500
        )


@app.post("/api/upload")
async def upload_ifc(request) -> JSONResponse:
    if not IFC_AVAILABLE:
        return JSONResponse({"error": "ifcopenshell not installed"}, status_code=500)

    form = await request.form()
    upload = form.get("file")
    if upload is None:
        return JSONResponse({"error": "No file provided"}, status_code=400)

    filename = getattr(upload, "filename", "") or ""
    if not filename.lower().endswith(".ifc"):
        return JSONResponse({"error": "Only .ifc files are supported"}, status_code=400)

    try:
        payload = await upload.read()
        return JSONResponse(load_ifc_bytes(filename, payload))
    except Exception as exc:
        return JSONResponse(
            {"error": f"Failed to parse IFC file: {exc}"}, status_code=500
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the FastHTML IFC web app")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--debug", action="store_true", help="Alias for --reload")
    args = parser.parse_args()

    should_reload = args.reload or args.debug
    if should_reload:
        uvicorn.run(
            "ifc_viewer.web.main:app", host=args.host, port=args.port, reload=True
        )
    else:
        uvicorn.run(app, host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
