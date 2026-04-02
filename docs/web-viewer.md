# Python IFC Viewer

This package contains a Python launcher and a browser-based IFC viewer.

## Run

```bash
python ifc_viewer.py
```

Then open the local URL shown in the terminal.

## Features

- Open local `.ifc` files by file picker or drag-and-drop
- Load a sample IFC model
- Orbit, pan, zoom, and fit model
- Double-click to select an element
- Inspect basic properties and browse the spatial tree
- Toggle light/dark theme

## Notes

- The viewer uses `three.js`, `web-ifc-three`, and `web-ifc` from CDN.
- It runs fully client-side; Python is only used to serve the static files.
- Large IFC files can take time to parse in the browser.
