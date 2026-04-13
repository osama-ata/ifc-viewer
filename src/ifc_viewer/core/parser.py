"""Core IFC parsing helpers shared across the project."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

try:
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element

    IFC_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on local environment
    IFC_AVAILABLE = False

ELEMENT_COLOURS_HEX = {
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


def hex_to_rgb(hex_colour: str) -> tuple[float, float, float]:
    """Convert a hex colour into normalized RGB floats."""
    h = hex_colour.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


IFC_COLORS_RGBA = {
    key: (*hex_to_rgb(value), 1.0) for key, value in ELEMENT_COLOURS_HEX.items()
}
IFC_COLORS_RGBA["default"] = (*hex_to_rgb(DEFAULT_COLOUR), 1.0)


def get_ifc_color(ifc_type: str) -> tuple[float, float, float, float]:
    """Return a display colour for a given IFC entity type."""
    return IFC_COLORS_RGBA.get(ifc_type, IFC_COLORS_RGBA["default"])


def extract_geometry(ifc_file) -> dict[str, Any]:
    """Extract geometry and metadata from an opened IFC model."""
    if not IFC_AVAILABLE:
        raise RuntimeError("ifcopenshell is not installed")

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("weld-vertices", False)

    elements_data: list[dict[str, Any]] = []
    structure = {
        "project": None,
        "sites": [],
        "buildings": [],
        "storeys": [],
        "elements": [],
    }

    projects = ifc_file.by_type("IfcProject")
    if projects:
        project = projects[0]
        structure["project"] = {
            "name": project.Name or "Unnamed Project",
            "id": project.id(),
        }

    geom_map: dict[int, dict[str, list[float] | list[int]]] = {}
    iterator = ifcopenshell.geom.iterator(settings, ifc_file)
    if iterator.initialize():
        while True:
            shape = iterator.get()
            geometry = shape.geometry
            geom_map[shape.id] = {
                "verts": list(geometry.verts),
                "faces": list(geometry.faces),
                "normals": list(geometry.normals)
                if hasattr(geometry, "normals")
                else [],
            }
            if not iterator.next():
                break

    for ifc_entity in ifc_file.by_type("IfcProduct"):
        entity_id = ifc_entity.id()
        ifc_class = ifc_entity.is_a()
        name = ifc_entity.Name or ifc_class
        global_id = ifc_entity.GlobalId if hasattr(ifc_entity, "GlobalId") else ""

        props: dict[str, str] = {}
        try:
            psets = ifcopenshell.util.element.get_psets(ifc_entity)
            for pset_name, pset_props in psets.items():
                for key, value in pset_props.items():
                    if key != "id":
                        props[f"{pset_name}.{key}"] = (
                            str(value) if value is not None else ""
                        )
        except Exception:
            pass

        colour_hex = ELEMENT_COLOURS_HEX.get(ifc_class, DEFAULT_COLOUR)
        r, g, b = hex_to_rgb(colour_hex)
        element: dict[str, Any] = {
            "id": entity_id,
            "globalId": global_id,
            "name": name,
            "type": ifc_class,
            "colour": colour_hex,
            "colourRGB": [r, g, b],
            "props": props,
            "hasGeometry": entity_id in geom_map,
        }
        if entity_id in geom_map:
            element["geometry"] = geom_map[entity_id]
        elements_data.append(element)

    all_verts: list[tuple[float, float, float]] = []
    for element in elements_data:
        geometry = element.get("geometry")
        if geometry:
            verts = geometry["verts"]
            for i in range(0, len(verts), 3):
                all_verts.append((verts[i], verts[i + 1], verts[i + 2]))

    bbox = None
    if all_verts:
        xs = [point[0] for point in all_verts]
        ys = [point[1] for point in all_verts]
        zs = [point[2] for point in all_verts]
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
            "geometricElements": sum(
                1 for element in elements_data if element["hasGeometry"]
            ),
            "schema": getattr(ifc_file, "schema", "unknown"),
        },
    }


def load_ifc_file(file_path: str | Path) -> dict[str, Any]:
    """Open an IFC file from disk and return serialized geometry/metadata."""
    if not IFC_AVAILABLE:
        raise RuntimeError("ifcopenshell is not installed")
    ifc_file = ifcopenshell.open(str(file_path))
    return extract_geometry(ifc_file)


def load_ifc_bytes(filename: str, content: bytes) -> dict[str, Any]:
    """Parse uploaded IFC bytes by writing to a temporary file first."""
    suffix = Path(filename).suffix or ".ifc"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = Path(tmp.name)
            temp_path.write_bytes(content)
        return load_ifc_file(temp_path)
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)
