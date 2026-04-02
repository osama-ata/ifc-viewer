# IFC Viewer 🏗️

A lightweight IFC/BIM viewer project with **three ways to explore models**:

- a **Flask web app** with server-side IFC parsing
- a **static browser viewer** powered by `three.js` + `web-ifc`
- a **desktop viewer** built with PyQt5 + OpenGL

The sample model lives at `data/Building-Architecture.ifc`.

---

## Project structure

```text
ifc-viewer/
├── src/ifc_viewer/            # canonical Python package
│   ├── __init__.py
│   ├── desktop_app.py         # PyQt/OpenGL desktop viewer
│   ├── flask_app.py           # Flask backend + IFC JSON API
│   ├── static_server.py       # simple static file server for the browser viewer
│   └── static/
│       └── ifc-viewer.html    # browser UI
├── app/                       # compatibility launchers and browser-facing assets
├── data/                      # sample IFC files
├── docs/                      # supporting documentation
├── archive/                   # old experiments / backups
├── app.py                     # compatibility entry point for the Flask app
├── ifc_viewer.py              # compatibility entry point for the desktop app
├── main.py                    # prints available launcher commands
├── pyproject.toml             # project metadata and scripts
└── requirements.txt
```

> The **canonical source code** now lives under `src/ifc_viewer/`. Top-level scripts are preserved for backward compatibility.

---

## Features

- ✅ **Desktop IFC viewer** with orbit, pan, zoom, selection, and property inspection
- ✅ **Browser IFC viewer** for quick local viewing in a web page
- ✅ **Flask API** for health checks, default-model loading, and IFC uploads
- ✅ **Sample data** included under `data/`
- ✅ **Organized `src/` layout** for cleaner maintenance and packaging

---

## Installation

### Recommended: `uv`

```bash
uv sync
```

### Alternative: pip

```bash
pip install -r requirements.txt
```

> `ifcopenshell` works best with Python `3.12` in this project.

---

## Quick start

| Mode | Command | Open in browser |
|---|---|---|
| Flask web app | `uv run python app.py` | `http://127.0.0.1:5000/` |
| Static browser viewer | `uv run python app/ifc_viewer.py` | `http://127.0.0.1:8000/app/ifc-viewer.html` |
| Desktop viewer | `uv run python ifc_viewer.py` | — |

You can also run:

```bash
uv run python main.py
```

to print the available launcher commands.

---

## Web API endpoints

When running the Flask app (`uv run python app.py`), these endpoints are available:

- `GET /` — serves the main browser viewer
- `GET /api/health` — simple health/status check
- `GET /api/default-model` — parses and returns `data/Building-Architecture.ifc`
- `POST /api/upload` — accepts an uploaded `.ifc` file and returns parsed geometry/metadata JSON
- `GET /data/<filename>` — serves sample model files from `data/`

Example upload:

```bash
curl -F 'file=@data/Building-Architecture.ifc' http://127.0.0.1:5000/api/upload
```

---

## Notes

- `data/Building-Architecture.ifc` is the default sample model used throughout the repo.
- If a port is already in use, pass a custom one such as `--port 5001` or `--port 8001`.
- The `app/` folder exists mainly to avoid breaking older paths and commands.
- Legacy and experimental code has been kept in `archive/` for reference.
