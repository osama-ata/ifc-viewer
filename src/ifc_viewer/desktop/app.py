"""
IFC Viewer - A Python-based BIM viewer using ifcopenshell + PyQt5 + OpenGL
"""

import sys
import os
import math
import numpy as np
from typing import Optional, List, Tuple, Dict

import ifcopenshell
import ifcopenshell.geom

from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QFileDialog,
    QTreeWidget,
    QTreeWidgetItem,
    QSplitter,
    QStatusBar,
    QToolBar,
    QAction,
    QFrame,
    QGroupBox,
    QScrollArea,
    QTextEdit,
    QMenuBar,
    QMenu,
    QMessageBox,
    QProgressBar,
    QDockWidget,
    QSlider,
    QCheckBox,
    QColorDialog,
    QTabWidget,
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QPoint
from PyQt5.QtGui import QColor, QPalette, QIcon, QFont, QCursor

from PyQt5.QtWidgets import QOpenGLWidget
from PyQt5.QtGui import QSurfaceFormat

from OpenGL.GL import *
from OpenGL.GLU import *
import OpenGL.GL as gl


# ─────────────────────────────────────────────
#  IFC Color Map by category
# ─────────────────────────────────────────────
IFC_COLORS = {
    "IfcWall": (0.85, 0.80, 0.72, 1.0),
    "IfcWallStandardCase": (0.85, 0.80, 0.72, 1.0),
    "IfcSlab": (0.65, 0.65, 0.65, 1.0),
    "IfcBeam": (0.55, 0.45, 0.35, 1.0),
    "IfcColumn": (0.70, 0.60, 0.50, 1.0),
    "IfcDoor": (0.60, 0.40, 0.20, 1.0),
    "IfcWindow": (0.50, 0.75, 0.90, 0.5),
    "IfcRoof": (0.60, 0.25, 0.25, 1.0),
    "IfcStair": (0.75, 0.65, 0.50, 1.0),
    "IfcRailing": (0.40, 0.40, 0.50, 1.0),
    "IfcFurnishingElement": (0.50, 0.70, 0.45, 1.0),
    "IfcFlowSegment": (0.30, 0.55, 0.80, 1.0),
    "IfcFlowFitting": (0.30, 0.55, 0.80, 1.0),
    "IfcFlowTerminal": (0.20, 0.65, 0.65, 1.0),
    "default": (0.70, 0.70, 0.70, 1.0),
}


def get_ifc_color(ifc_type: str) -> Tuple[float, float, float, float]:
    return IFC_COLORS.get(ifc_type, IFC_COLORS["default"])


# ─────────────────────────────────────────────
#  Mesh data class
# ─────────────────────────────────────────────
class IFCMesh:
    def __init__(self, entity, vertices, faces, color):
        self.entity = entity
        self.vertices = vertices  # np.array (N,3) float32
        self.faces = faces  # np.array (M,3) int32
        self.color = color
        self.normals = self._compute_normals()
        self.visible = True

    def _compute_normals(self) -> np.ndarray:
        normals = np.zeros_like(self.vertices)
        v0 = self.vertices[self.faces[:, 0]]
        v1 = self.vertices[self.faces[:, 1]]
        v2 = self.vertices[self.faces[:, 2]]
        fn = np.cross(v1 - v0, v2 - v0)
        for i, face in enumerate(self.faces):
            normals[face[0]] += fn[i]
            normals[face[1]] += fn[i]
            normals[face[2]] += fn[i]
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return (normals / norms).astype(np.float32)

    @property
    def center(self):
        return self.vertices.mean(axis=0)


# ─────────────────────────────────────────────
#  Background loader thread
# ─────────────────────────────────────────────
class IFCLoaderThread(QThread):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(list, object)  # meshes, ifc_file
    error = pyqtSignal(str)

    def __init__(self, filepath):
        super().__init__()
        self.filepath = filepath

    def run(self):
        try:
            self.progress.emit(5, "Opening IFC file…")
            ifc = ifcopenshell.open(self.filepath)

            settings = ifcopenshell.geom.settings()
            settings.set(settings.USE_WORLD_COORDS, True)

            # Collect all building elements
            elements = []
            for ifc_type in IFC_COLORS:
                if ifc_type == "default":
                    continue
                try:
                    elements.extend(ifc.by_type(ifc_type))
                except Exception:
                    pass
            # Also grab everything else
            all_products = ifc.by_type("IfcProduct")
            existing_ids = {e.id() for e in elements}
            for p in all_products:
                if p.id() not in existing_ids:
                    elements.append(p)

            total = len(elements)
            if total == 0:
                self.error.emit("No geometry found in the file.")
                return

            meshes = []
            for i, entity in enumerate(elements):
                pct = 10 + int(85 * i / total)
                self.progress.emit(pct, f"Processing {entity.is_a()} ({i + 1}/{total})")
                try:
                    shape = ifcopenshell.geom.create_shape(settings, entity)
                    geo = shape.geometry
                    verts = np.array(geo.verts, dtype=np.float32).reshape(-1, 3)
                    faces = np.array(geo.faces, dtype=np.int32).reshape(-1, 3)
                    if len(verts) == 0 or len(faces) == 0:
                        continue
                    color = get_ifc_color(entity.is_a())
                    meshes.append(IFCMesh(entity, verts, faces, color))
                except Exception:
                    pass

            self.progress.emit(100, f"Loaded {len(meshes)} objects.")
            self.finished.emit(meshes, ifc)
        except Exception as e:
            self.error.emit(str(e))


# ─────────────────────────────────────────────
#  OpenGL 3-D viewport
# ─────────────────────────────────────────────
class GLViewport(QOpenGLWidget):
    meshClicked = pyqtSignal(object)  # emits IFCMesh or None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.meshes: List[IFCMesh] = []
        self.selected_mesh: Optional[IFCMesh] = None

        # Camera
        self.cam_dist = 50.0
        self.cam_yaw = 30.0
        self.cam_pitch = 30.0
        self.cam_target = np.array([0.0, 0.0, 0.0])
        self.pan_speed = 0.1

        # Mouse state
        self._last_pos = QPoint()
        self._mouse_btn = None

        # Rendering options
        self.show_grid = True
        self.show_axes = True
        self.wireframe = False
        self.bg_color = (0.15, 0.17, 0.20, 1.0)

        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    # ── scene ──
    def load_meshes(self, meshes: List[IFCMesh]):
        self.meshes = meshes
        if meshes:
            all_v = np.concatenate([m.vertices for m in meshes])
            center = all_v.mean(axis=0)
            span = np.linalg.norm(all_v.max(axis=0) - all_v.min(axis=0))
            self.cam_target = center
            self.cam_dist = span * 0.9
        self.update()

    def clear(self):
        self.meshes = []
        self.selected_mesh = None
        self.update()

    # ── Qt overrides ──
    def initializeGL(self):
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_LIGHT1)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_NORMALIZE)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glShadeModel(GL_SMOOTH)

        # Lights
        glLightfv(GL_LIGHT0, GL_POSITION, [1.0, 2.0, 3.0, 0.0])
        glLightfv(GL_LIGHT0, GL_DIFFUSE, [0.85, 0.85, 0.85, 1.0])
        glLightfv(GL_LIGHT0, GL_AMBIENT, [0.25, 0.25, 0.25, 1.0])
        glLightfv(GL_LIGHT1, GL_POSITION, [-2.0, -1.0, 1.0, 0.0])
        glLightfv(GL_LIGHT1, GL_DIFFUSE, [0.35, 0.35, 0.35, 1.0])

    def resizeGL(self, w, h):
        if h == 0:
            h = 1
        glViewport(0, 0, w, h)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(45.0, w / h, 0.01, 10000.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self):
        bg = self.bg_color
        glClearColor(*bg)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glLoadIdentity()
        self._set_camera()

        if self.show_grid:
            self._draw_grid()
        if self.show_axes:
            self._draw_axes()

        if self.wireframe:
            glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
        else:
            glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)

        # Draw opaque first, transparent second
        opaque = [m for m in self.meshes if m.visible and m.color[3] >= 1.0]
        transp = [m for m in self.meshes if m.visible and m.color[3] < 1.0]
        for m in opaque:
            self._draw_mesh(m)
        for m in transp:
            self._draw_mesh(m)

        # Selected highlight
        if self.selected_mesh and self.selected_mesh.visible:
            self._draw_highlight(self.selected_mesh)

    # ── camera ──
    def _set_camera(self):
        yaw = math.radians(self.cam_yaw)
        pitch = math.radians(self.cam_pitch)
        cx = self.cam_target[0] + self.cam_dist * math.cos(pitch) * math.sin(yaw)
        cy = self.cam_target[1] + self.cam_dist * math.sin(pitch)
        cz = self.cam_target[2] + self.cam_dist * math.cos(pitch) * math.cos(yaw)
        gluLookAt(
            cx,
            cy,
            cz,
            self.cam_target[0],
            self.cam_target[1],
            self.cam_target[2],
            0,
            1,
            0,
        )

    # ── drawing helpers ──
    def _draw_mesh(self, mesh: IFCMesh, override_color=None):
        color = override_color or mesh.color
        glColor4f(*color)
        glBegin(GL_TRIANGLES)
        for face in mesh.faces:
            for idx in face:
                glNormal3fv(mesh.normals[idx])
                glVertex3fv(mesh.vertices[idx])
        glEnd()

    def _draw_highlight(self, mesh: IFCMesh):
        glDisable(GL_LIGHTING)
        glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
        glLineWidth(2.0)
        glColor4f(1.0, 0.8, 0.0, 1.0)
        glBegin(GL_TRIANGLES)
        for face in mesh.faces:
            for idx in face:
                glVertex3fv(mesh.vertices[idx])
        glEnd()
        glLineWidth(1.0)
        glPolygonMode(GL_FRONT_AND_BACK, GL_FILL if not self.wireframe else GL_LINE)
        glEnable(GL_LIGHTING)

    def _draw_grid(self):
        glDisable(GL_LIGHTING)
        glLineWidth(1.0)
        glColor4f(0.3, 0.3, 0.3, 0.6)
        n, step = 20, 1
        sz = n * step
        y = self.cam_target[1] - abs(self.cam_target[1]) * 0.01
        glBegin(GL_LINES)
        for i in range(-n, n + 1):
            x = i * step
            glVertex3f(x + self.cam_target[0], y, -sz + self.cam_target[2])
            glVertex3f(x + self.cam_target[0], y, sz + self.cam_target[2])
            glVertex3f(-sz + self.cam_target[0], y, x + self.cam_target[2])
            glVertex3f(sz + self.cam_target[0], y, x + self.cam_target[2])
        glEnd()
        glEnable(GL_LIGHTING)

    def _draw_axes(self):
        glDisable(GL_LIGHTING)
        glLineWidth(3.0)
        o = self.cam_target
        L = self.cam_dist * 0.06
        glBegin(GL_LINES)
        glColor3f(1, 0, 0)
        glVertex3fv(o)
        glVertex3f(o[0] + L, o[1], o[2])
        glColor3f(0, 1, 0)
        glVertex3fv(o)
        glVertex3f(o[0], o[1] + L, o[2])
        glColor3f(0, 0, 1)
        glVertex3fv(o)
        glVertex3f(o[0], o[1], o[2] + L)
        glEnd()
        glLineWidth(1.0)
        glEnable(GL_LIGHTING)

    # ── mouse ──
    def mousePressEvent(self, event):
        self._last_pos = event.pos()
        self._mouse_btn = event.button()

    def mouseMoveEvent(self, event):
        dx = event.x() - self._last_pos.x()
        dy = event.y() - self._last_pos.y()
        if self._mouse_btn == Qt.LeftButton:
            self.cam_yaw += dx * 0.5
            self.cam_pitch = max(-89, min(89, self.cam_pitch - dy * 0.5))
        elif self._mouse_btn == Qt.MiddleButton:
            # Pan
            yaw = math.radians(self.cam_yaw)
            right = np.array([math.cos(yaw), 0, -math.sin(yaw)])
            up = np.array([0, 1, 0])
            spd = self.cam_dist * 0.002
            self.cam_target -= right * dx * spd
            self.cam_target += up * dy * spd
        self._last_pos = event.pos()
        self.update()

    def mouseReleaseEvent(self, event):
        # Simple pick by nearest mesh center
        if event.button() == Qt.LeftButton:
            dx = abs(event.x() - self._last_pos.x())
            dy = abs(event.y() - self._last_pos.y())
            if dx < 3 and dy < 3:
                self._pick(event.x(), event.y())
        self._mouse_btn = None

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        factor = 0.85 if delta > 0 else 1.15
        self.cam_dist = max(0.1, self.cam_dist * factor)
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F:
            self.fit_all()
        elif event.key() == Qt.Key_G:
            self.show_grid = not self.show_grid
            self.update()
        elif event.key() == Qt.Key_W:
            self.wireframe = not self.wireframe
            self.update()

    # ── pick ──
    def _pick(self, mx, my):
        if not self.meshes:
            return
        # Unproject mouse to ray and find nearest mesh center
        viewport = glGetIntegerv(GL_VIEWPORT)
        modelview = glGetDoublev(GL_MODELVIEW_MATRIX)
        projection = glGetDoublev(GL_PROJECTION_MATRIX)
        wy = viewport[3] - my
        try:
            near = np.array(gluUnProject(mx, wy, 0.0, modelview, projection, viewport))
            far = np.array(gluUnProject(mx, wy, 1.0, modelview, projection, viewport))
        except Exception:
            return
        ray_dir = far - near
        ray_dir /= np.linalg.norm(ray_dir) + 1e-9

        best, best_d = None, 1e18
        for m in self.meshes:
            if not m.visible:
                continue
            c = m.center
            oc = near - c
            b = np.dot(oc, ray_dir)
            # Rough bounding sphere
            r = np.linalg.norm(m.vertices.max(axis=0) - m.vertices.min(axis=0)) * 0.5
            disc = b * b - (np.dot(oc, oc) - r * r)
            if disc >= 0:
                d = -b - math.sqrt(disc)
                if 0 < d < best_d:
                    best_d = d
                    best = m

        if best is not self.selected_mesh:
            self.selected_mesh = best
            self.meshClicked.emit(best)
            self.update()

    def fit_all(self):
        if self.meshes:
            all_v = np.concatenate([m.vertices for m in self.meshes])
            self.cam_target = all_v.mean(axis=0)
            span = np.linalg.norm(all_v.max(axis=0) - all_v.min(axis=0))
            self.cam_dist = span * 0.9
        self.update()


# ─────────────────────────────────────────────
#  Properties panel
# ─────────────────────────────────────────────
class PropertiesPanel(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.title = QLabel("No element selected")
        self.title.setFont(QFont("Segoe UI", 10, QFont.Bold))
        layout.addWidget(self.title)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(QFont("Consolas", 9))
        layout.addWidget(self.text)

    def show_mesh(self, mesh: Optional[IFCMesh]):
        if mesh is None:
            self.title.setText("No element selected")
            self.text.clear()
            return
        e = mesh.entity
        self.title.setText(f"{e.is_a()}  #{e.id()}")
        lines = [f"Type:  {e.is_a()}", f"ID:    #{e.id()}"]
        if hasattr(e, "Name") and e.Name:
            lines.append(f"Name:  {e.Name}")
        if hasattr(e, "Description") and e.Description:
            lines.append(f"Desc:  {e.Description}")
        if hasattr(e, "ObjectType") and e.ObjectType:
            lines.append(f"ObjType: {e.ObjectType}")
        # Psets
        if hasattr(e, "IsDefinedBy"):
            for rel in e.IsDefinedBy:
                if rel.is_a("IfcRelDefinesByProperties"):
                    pset = rel.RelatingPropertyDefinition
                    if pset.is_a("IfcPropertySet"):
                        lines.append(f"\n[{pset.Name}]")
                        for prop in pset.HasProperties:
                            if hasattr(prop, "NominalValue") and prop.NominalValue:
                                lines.append(
                                    f"  {prop.Name}: {prop.NominalValue.wrappedValue}"
                                )
        self.text.setPlainText("\n".join(lines))


# ─────────────────────────────────────────────
#  Tree panel
# ─────────────────────────────────────────────
class SceneTree(QTreeWidget):
    meshSelected = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.setHeaderLabels(["Element", "ID"])
        self.setColumnWidth(0, 180)
        self._mesh_map: Dict[int, IFCMesh] = {}
        self.itemClicked.connect(self._on_click)

    def populate(self, meshes: List[IFCMesh]):
        self.clear()
        self._mesh_map = {}
        groups: Dict[str, QTreeWidgetItem] = {}
        for m in meshes:
            t = m.entity.is_a()
            if t not in groups:
                gi = QTreeWidgetItem([t, ""])
                gi.setFont(0, QFont("Segoe UI", 9, QFont.Bold))
                self.addTopLevelItem(gi)
                groups[t] = gi
            name = getattr(m.entity, "Name", None) or f"#{m.entity.id()}"
            child = QTreeWidgetItem([name, str(m.entity.id())])
            groups[t].addChild(child)
            self._mesh_map[id(child)] = m
        self.expandAll()

    def _on_click(self, item, col):
        m = self._mesh_map.get(id(item))
        if m:
            self.meshSelected.emit(m)

    def highlight(self, mesh: Optional[IFCMesh]):
        pass  # selection sync could be added here


# ─────────────────────────────────────────────
#  Main Window
# ─────────────────────────────────────────────
class IFCViewerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IFC Viewer")
        self.resize(1280, 780)
        self._loader: Optional[IFCLoaderThread] = None
        self._ifc = None

        self._build_ui()
        self._apply_dark_theme()

    # ── UI construction ──
    def _build_ui(self):
        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Splitter: tree + viewport + props
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        # Left: scene tree
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(4, 4, 4, 4)
        lv.addWidget(QLabel("Scene Tree"))
        self.tree = SceneTree()
        lv.addWidget(self.tree)
        splitter.addWidget(left)

        # Center: GL + toolbar
        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.gl = GLViewport()
        cv.addWidget(self.gl, 1)
        cv.addWidget(self._build_view_toolbar())
        splitter.addWidget(center)

        # Right: properties
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 4, 4, 4)
        rv.addWidget(QLabel("Properties"))
        self.props = PropertiesPanel()
        rv.addWidget(self.props)
        splitter.addWidget(right)

        splitter.setSizes([220, 820, 260])

        # Status bar
        self.statusBar().showMessage("Ready – open an IFC file to begin")
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setMaximumWidth(250)
        self.statusBar().addPermanentWidget(self.progress)

        # Signals
        self.gl.meshClicked.connect(self._on_mesh_clicked)
        self.tree.meshSelected.connect(self._on_tree_selection)

        # Menu
        self._build_menu()

    def _build_view_toolbar(self):
        tb = QToolBar("View")
        tb.setMovable(False)

        open_act = QAction("Open IFC", self)
        open_act.triggered.connect(self.open_file)
        tb.addAction(open_act)
        tb.addSeparator()

        fit_act = QAction("Fit All (F)", self)
        fit_act.triggered.connect(self.gl.fit_all)
        tb.addAction(fit_act)

        wire_act = QAction("Wireframe (W)", self)
        wire_act.setCheckable(True)
        wire_act.toggled.connect(self._toggle_wireframe)
        tb.addAction(wire_act)

        grid_act = QAction("Grid (G)", self)
        grid_act.setCheckable(True)
        grid_act.setChecked(True)
        grid_act.toggled.connect(self._toggle_grid)
        tb.addAction(grid_act)

        axes_act = QAction("Axes", self)
        axes_act.setCheckable(True)
        axes_act.setChecked(True)
        axes_act.toggled.connect(self._toggle_axes)
        tb.addAction(axes_act)

        tb.addSeparator()
        front_act = QAction("Front", self)
        front_act.triggered.connect(lambda: self._set_view(0, 0))
        tb.addAction(front_act)
        top_act = QAction("Top", self)
        top_act.triggered.connect(lambda: self._set_view(0, 89))
        tb.addAction(top_act)
        iso_act = QAction("Iso", self)
        iso_act.triggered.connect(lambda: self._set_view(45, 30))
        tb.addAction(iso_act)

        return tb

    def _build_menu(self):
        mb = self.menuBar()
        file_menu = mb.addMenu("File")
        open_act = QAction("Open IFC…", self)
        open_act.setShortcut("Ctrl+O")
        open_act.triggered.connect(self.open_file)
        file_menu.addAction(open_act)
        file_menu.addSeparator()
        quit_act = QAction("Quit", self)
        quit_act.setShortcut("Ctrl+Q")
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        view_menu = mb.addMenu("View")
        fit_act = QAction("Fit All", self)
        fit_act.setShortcut("F")
        fit_act.triggered.connect(self.gl.fit_all)
        view_menu.addAction(fit_act)

        help_menu = mb.addMenu("Help")
        about_act = QAction("About", self)
        about_act.triggered.connect(self._show_about)
        help_menu.addAction(about_act)
        controls_act = QAction("Controls", self)
        controls_act.triggered.connect(self._show_controls)
        help_menu.addAction(controls_act)

    # ── actions ──
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open IFC File", "", "IFC Files (*.ifc *.ifczip);;All Files (*)"
        )
        if path:
            self._load(path)

    def _load(self, path):
        self.gl.clear()
        self.tree.clear()
        self.props.show_mesh(None)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.statusBar().showMessage(f"Loading {os.path.basename(path)}…")

        self._loader = IFCLoaderThread(path)
        self._loader.progress.connect(self._on_progress)
        self._loader.finished.connect(self._on_loaded)
        self._loader.error.connect(self._on_error)
        self._loader.start()

    def _on_progress(self, pct, msg):
        self.progress.setValue(pct)
        self.statusBar().showMessage(msg)

    def _on_loaded(self, meshes, ifc):
        self._ifc = ifc
        self.gl.load_meshes(meshes)
        self.tree.populate(meshes)
        self.progress.setVisible(False)
        self.statusBar().showMessage(
            f"Loaded {len(meshes)} objects  |  "
            f"Scroll=zoom  LMB=orbit  MMB=pan  Click=select  F=fit"
        )

    def _on_error(self, msg):
        self.progress.setVisible(False)
        self.statusBar().showMessage("Error: " + msg)
        QMessageBox.critical(self, "Load Error", msg)

    def _on_mesh_clicked(self, mesh):
        self.props.show_mesh(mesh)
        self.tree.highlight(mesh)

    def _on_tree_selection(self, mesh):
        self.gl.selected_mesh = mesh
        self.gl.update()
        self.props.show_mesh(mesh)

    def _toggle_wireframe(self, on):
        self.gl.wireframe = on
        self.gl.update()

    def _toggle_grid(self, on):
        self.gl.show_grid = on
        self.gl.update()

    def _toggle_axes(self, on):
        self.gl.show_axes = on
        self.gl.update()

    def _set_view(self, yaw, pitch):
        self.gl.cam_yaw = yaw
        self.gl.cam_pitch = pitch
        self.gl.update()

    def _show_about(self):
        QMessageBox.about(
            self,
            "About IFC Viewer",
            "<b>IFC Viewer</b><br>"
            "Built with Python + ifcopenshell + PyQt5 + OpenGL<br><br>"
            "Open any .ifc file to explore your BIM model.",
        )

    def _show_controls(self):
        QMessageBox.information(
            self,
            "Controls",
            "Mouse Controls:\n"
            "  Left drag       – Orbit\n"
            "  Middle drag     – Pan\n"
            "  Scroll wheel    – Zoom\n"
            "  Left click      – Select element\n\n"
            "Keyboard:\n"
            "  F               – Fit all\n"
            "  W               – Toggle wireframe\n"
            "  G               – Toggle grid\n"
            "  Ctrl+O          – Open file\n"
            "  Ctrl+Q          – Quit",
        )

    # ── dark theme ──
    def _apply_dark_theme(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #1e2127; color: #abb2bf; }
            QMenuBar { background: #21252b; color: #abb2bf; }
            QMenuBar::item:selected { background: #2c313a; }
            QMenu { background: #21252b; color: #abb2bf; border: 1px solid #3e4451; }
            QMenu::item:selected { background: #2c313a; }
            QToolBar { background: #21252b; border-bottom: 1px solid #3e4451; spacing: 4px; }
            QToolButton { background: transparent; color: #abb2bf; padding: 4px 8px; border-radius: 3px; }
            QToolButton:hover { background: #2c313a; }
            QToolButton:checked { background: #3e4451; color: #61afef; }
            QTreeWidget { background: #282c34; border: none; color: #abb2bf; }
            QTreeWidget::item:selected { background: #3e4451; }
            QTextEdit { background: #282c34; border: none; color: #98c379; }
            QStatusBar { background: #21252b; color: #5c6370; }
            QProgressBar { background: #282c34; border: 1px solid #3e4451; border-radius: 3px; }
            QProgressBar::chunk { background: #61afef; border-radius: 2px; }
            QSplitter::handle { background: #3e4451; }
            QLabel { color: #5c6370; font-size: 11px; padding: 2px; }
        """)


# ─────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────
def main():
    fmt = QSurfaceFormat()
    fmt.setSamples(4)
    fmt.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(fmt)

    app = QApplication(sys.argv)
    app.setApplicationName("IFC Viewer")
    app.setOrganizationName("BIMTools")

    win = IFCViewerWindow()
    win.show()

    # Auto-open from CLI arg
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        win._load(sys.argv[1])

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
