# IFC Viewer 🏗️

A lightweight IFC/BIM viewer project built around a **FastHTML web app** and a **PyQt desktop app**, with shared parsing logic under a clean `src/` layout.

The included sample model is `data/Building-Architecture.ifc`.

---

## Project structure

```text
ifc-viewer/
├── data/                          # sample IFC files
├── docs/                          # supporting notes and docs
├── tests/                         # parser regression tests
├── src/
│   └── ifc_viewer/
│       ├── __init__.py
│       ├── cli.py                 # consolidated CLI entry points
│       ├── core/
│       │   ├── __init__.py
│       │   └── parser.py          # shared IFC parsing + color maps
│       ├── desktop/
│       │   ├── __init__.py
│       │   └── app.py             # desktop app entry point
│       └── web/
│           ├── __init__.py
│           ├── main.py            # FastHTML app + API routes
│           └── static/
│               ├── style.css
│               └── viewer.js      # Three.js model renderer
├── pyproject.toml
├── uv.lock
└── README.md
```

---

## Features

- ✅ **FastHTML web UI** built in Python instead of raw HTML templates
- ✅ **Three.js viewer** for orbit, pan, zoom, and selection in the browser
- ✅ **PyQt desktop viewer** for native desktop exploration
- ✅ **Shared IFC parser** used by both web and desktop code paths
- ✅ **Upload + default model endpoints** for loading IFC files through the web app
- ✅ **`src/` package layout** for maintainability and packaging best practices

---

## Installation

### Recommended

```bash
uv sync
```

> `ifcopenshell` works best with Python `3.12` in this project.

---

## Run the app

### FastHTML web app

```bash
uv run ifc-web
```

Open:

```text
http://127.0.0.1:5000/
```

### Desktop app

```bash
uv run ifc-desktop
```

---

## Web API endpoints

When the FastHTML app is running, these endpoints are available:

- `GET /` — FastHTML UI
- `GET /api/health` — health/status check
- `GET /api/default-model` — parses and returns the sample IFC model
- `POST /api/upload` — accepts an uploaded `.ifc` file and returns parsed geometry/metadata JSON
- `GET /data/<filename>` — serves sample IFC files from `data/`
- `GET /style.css` and `GET /viewer.js` — web app assets

Example upload:

```bash
curl -F 'file=@data/Building-Architecture.ifc' http://127.0.0.1:5000/api/upload
```

---

## Testing

Run the parser test suite with:

```bash
uv run python -m unittest tests/test_parser.py
```

---

## Notes

- `src/ifc_viewer/core/parser.py` is the shared engine for IFC extraction.
- The browser renderer lives in `src/ifc_viewer/web/static/viewer.js`.
- If a port is already in use, pass a custom one such as `--port 5001`.
