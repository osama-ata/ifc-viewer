"""
IFC Viewer - Flask Backend
Parses IFC files and serves geometry + metadata as JSON for the 3D viewer.
"""

import argparse
import tempfile
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory

try:
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element
    import ifcopenshell.util.placement

    IFC_AVAILABLE = True
except ImportError:
    IFC_AVAILABLE = False

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parents[1]
STATIC_DIR = PACKAGE_DIR / "static"
DATA_DIR = PROJECT_ROOT / "data"

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/app")

# IFC element type → colour (hex)
ELEMENT_COLOURS = {
    "IfcWall": "#C8B8A2",
    "IfcWallStandardCase": "#C8B8A2",
    "IfcSlab": "#9BAEC8",
    "IfcColumn": "#E8D5B0",
    "IfcBeam": "#D4A76A",
    "IfcDoor": "#8B6F47",
    "IfcWindow": "#A8D8EA",
    "IfcRoof": "#B5651D",
    "IfcStair": "#CD853F",
    "IfcRailing": "#708090",
    "IfcFurnishingElement": "#DEB887",
    "IfcPlate": "#BDB76B",
    "IfcMember": "#CD853F",
    "IfcCovering": "#F5DEB3",
    "IfcSpace": "#E8F4F8",
    "IfcOpeningElement": "#FF6B6B",
    "IfcBuildingElementProxy": "#AAAAAA",
}
DEFAULT_COLOUR = "#AAAAAA"


def hex_to_rgb(hex_colour: str) -> tuple:
    h = hex_colour.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def extract_geometry(ifc_file) -> dict:
    """Extract all geometry and metadata from an IFC model."""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("weld-vertices", False)

    elements_data = []
    structure = {
        "project": None,
        "sites": [],
        "buildings": [],
        "storeys": [],
        "elements": [],
    }

    # Build spatial hierarchy
    projects = ifc_file.by_type("IfcProject")
    if projects:
        p = projects[0]
        structure["project"] = {"name": p.Name or "Unnamed Project", "id": p.id()}

    # Geometry iterator
    geom_map = {}
    iterator = ifcopenshell.geom.iterator(settings, ifc_file)
    if iterator.initialize():
        while True:
            shape = iterator.get()
            geom = shape.geometry
            verts_flat = list(geom.verts)
            faces_flat = list(geom.faces)
            normals_flat = list(geom.normals) if hasattr(geom, "normals") else []
            geom_map[shape.id] = {
                "verts": verts_flat,
                "faces": faces_flat,
                "normals": normals_flat,
            }
            if not iterator.next():
                break

    # Collect element metadata
    for ifc_entity in ifc_file.by_type("IfcProduct"):
        eid = ifc_entity.id()
        ifc_class = ifc_entity.is_a()
        name = ifc_entity.Name or ifc_class
        global_id = ifc_entity.GlobalId if hasattr(ifc_entity, "GlobalId") else ""

        # Properties
        props = {}
        try:
            psets = ifcopenshell.util.element.get_psets(ifc_entity)
            for pset_name, pset_props in psets.items():
                for k, v in pset_props.items():
                    if k != "id":
                        props[f"{pset_name}.{k}"] = str(v) if v is not None else ""
        except Exception:
            pass

        colour_hex = ELEMENT_COLOURS.get(ifc_class, DEFAULT_COLOUR)
        r, g, b = hex_to_rgb(colour_hex)

        elem = {
            "id": eid,
            "globalId": global_id,
            "name": name,
            "type": ifc_class,
            "colour": colour_hex,
            "colourRGB": [r, g, b],
            "props": props,
            "hasGeometry": eid in geom_map,
        }

        if eid in geom_map:
            elem["geometry"] = geom_map[eid]

        elements_data.append(elem)

    # Bounding box
    all_verts = []
    for e in elements_data:
        if "geometry" in e:
            v = e["geometry"]["verts"]
            for i in range(0, len(v), 3):
                all_verts.append((v[i], v[i + 1], v[i + 2]))

    bbox = None
    if all_verts:
        xs = [p[0] for p in all_verts]
        ys = [p[1] for p in all_verts]
        zs = [p[2] for p in all_verts]
        bbox = {
            "min": [min(xs), min(ys), min(zs)],
            "max": [max(xs), max(ys), max(zs)],
            "center": [
                (min(xs) + max(xs)) / 2,
                (min(ys) + max(ys)) / 2,
                (min(zs) + max(zs)) / 2,
            ],
        }

    return {
        "structure": structure,
        "elements": elements_data,
        "bbox": bbox,
        "stats": {
            "totalElements": len(elements_data),
            "geometricElements": sum(1 for e in elements_data if e["hasGeometry"]),
            "schema": ifc_file.schema,
        },
    }


@app.route("/")
def index():
    viewer_file = STATIC_DIR / "ifc-viewer.html"
    if not viewer_file.exists():
        return jsonify(
            {"error": "src/ifc_viewer/static/ifc-viewer.html not found"}
        ), 404
    return send_from_directory(STATIC_DIR, "ifc-viewer.html")


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


@app.route("/data/<path:filename>")
def serve_data(filename: str):
    return send_from_directory(DATA_DIR, filename)


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify(
        {
            "ok": True,
            "ifcAvailable": IFC_AVAILABLE,
            "defaultModelExists": (DATA_DIR / "Building-Architecture.ifc").exists(),
        }
    )


@app.route("/api/default-model", methods=["GET"])
def default_model():
    if not IFC_AVAILABLE:
        return jsonify({"error": "ifcopenshell not installed"}), 500

    model_path = DATA_DIR / "Building-Architecture.ifc"
    if not model_path.exists():
        return jsonify({"error": f"Default model not found: {model_path}"}), 404

    try:
        ifc_file = ifcopenshell.open(str(model_path))
        return jsonify(extract_geometry(ifc_file))
    except Exception as exc:
        return jsonify({"error": f"Failed to load default model: {exc}"}), 500


@app.route("/api/upload", methods=["POST"])
def upload_ifc():
    if not IFC_AVAILABLE:
        return jsonify({"error": "ifcopenshell not installed"}), 500

    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    f = request.files["file"]
    if not f or not f.filename:
        return jsonify({"error": "No filename provided"}), 400

    if not f.filename.lower().endswith(".ifc"):
        return jsonify({"error": "Only .ifc files are supported"}), 400

    temp_path = None
    try:
        suffix = Path(f.filename).suffix or ".ifc"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = Path(tmp.name)

        f.save(temp_path)
        ifc_file = ifcopenshell.open(str(temp_path))
        return jsonify(extract_geometry(ifc_file))
    except Exception as exc:
        return jsonify({"error": f"Failed to parse IFC file: {exc}"}), 500
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Run the Flask IFC backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
