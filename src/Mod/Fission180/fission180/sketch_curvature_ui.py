# SPDX-License-Identifier: LGPL-2.1-or-later
"""Toggle Curvature Display on a sketch spline, in the open sketch (Fusion: right-click the
spline > Toggle Curvature Display; its Setup Curvature Display dialog sets Density and Scale;
the same command again hides it: Autodesk help "Analyze curvature of edges"). The comb is
sketch_curvature.comb (INSPECT's comb math).

- Right-click a spline (or with it selected) > Toggle Curvature Display: its comb shows (a
  tooth at each of Density points, away from the centre of curvature, as long as the bend is
  tight; a line joins their tips) and the CURVATURE DISPLAY box opens with Density and Scale
  (they change the comb at once; OK closes the box). The same entry again hides it.
- The comb follows the spline: redrawn when the sketch changes, and while one of its points
  is dragged (from FreeCAD's own drawing of the spline during the drag, read after each move).
- It belongs to the open sketch: Finish Sketch clears it (sketch_mode's parts), next to the
  tangent handles' overlay (sketch_spline_handle_ui), each in its own node. **Guess**: Fusion
  keeps the display with the curve; here it lasts while the sketch is open.

Never lets an exception out (warn() and carry on).
"""

import FreeCADGui as Gui

from . import log, sketch_at_hand, ui_icon_path, warn
from . import sketch_curvature as model
from .compat import QtCore, QtWidgets
from .number_box import NumberBox, WholeBox
from .i18n import tr

BSPLINE = "Part::GeomBSplineCurve"
_AT_HAND = {"sketch": None, "found": None}  # "sketch": its sketch_at_hand.mark


def _session():
    try:
        from . import sketch_mode

        return sketch_mode.current()
    except Exception:
        return None


def _geometry_id(sketch, index):
    try:
        return sketch.getGeometryId(index)
    except Exception:
        return ("tag", sketch.Geometry[index].Tag)


def _index_of(sketch, gid):
    for i in range(len(sketch.Geometry)):
        if _geometry_id(sketch, i) == gid:
            return i
    return None


# -- which spline the menu means --------------------------------------------------------------
def _selected_spline(sketch):
    try:
        for sel in Gui.Selection.getSelectionEx():
            if sel.Object is not sketch:
                continue
            for name in sel.SubElementNames:
                short = name.rsplit(".", 1)[-1]
                if short.startswith("Edge"):
                    i = int(short[4:]) - 1
                    if 0 <= i < len(sketch.Geometry) and sketch.Geometry[i].TypeId == BSPLINE:
                        return i
    except Exception:
        pass
    return None


def remember_at_hand(session, global_pos=None):
    """The right-click menu opens: the spline selected, else under the pointer, is the one
    Toggle Curvature Display means. Returns its index or None."""
    found = None
    try:
        sketch = session.sketch
        found = _selected_spline(sketch)
        if found is None and global_pos is not None and session.gl is not None:
            g = session.select.curve_at(session.gl.mapFromGlobal(global_pos))
            if g is not None and 0 <= g < len(sketch.Geometry) and sketch.Geometry[g].TypeId == BSPLINE:
                found = g
        _AT_HAND.update(
            sketch=sketch_at_hand.mark(sketch) if found is not None else None,
            found=_geometry_id(sketch, found) if found is not None else None,
        )
    except Exception as exc:
        warn("Curvature Display: %s" % exc)
    return found


def at_hand(sketch):
    if _AT_HAND["found"] is None or not sketch_at_hand.holds(_AT_HAND["sketch"], sketch):
        return None
    return _index_of(sketch, _AT_HAND["found"])


def marking_entries(center=None):
    """Toggle Curvature Display while a spline is selected or under the pointer."""
    try:
        session = _session()
        if session is None or session.tool_running():
            return []
        if remember_at_hand(session, center) is None:
            return []
        from .ribbon_config import item

        return [item(tr("Toggle Curvature Display"), "Fission180_SketchCurvatureDisplay", "curvature")]
    except Exception as exc:
        warn("Curvature Display: %s" % exc)
        return []


# -- the combs of one open sketch ---------------------------------------------------------------
class Combs:
    """The curvature combs shown in one open sketch (Fusion's Toggle Curvature Display)."""

    NAME = "Fission180CurvatureCombs"
    COLOR = "#c46bff"

    def __init__(self, session):
        self.session = session
        self.on = []  # geometry ids of the splines whose comb shows
        self.density = model.DENSITY
        self.scale = model.SCALE
        self.kept_nodes = {}
        self.placed = False
        self.drawn = {}  # {spline index: comb} drawn last (for the tests)
        self.live = False  # the last drawing followed a drag
        self._follow_pending = False

    # what shows
    def is_on(self, geo):
        return _geometry_id(self.session.sketch, geo) in self.on

    def toggle(self, geo):
        """Show or hide the comb of spline `geo`. Returns True when it shows now."""
        gid = _geometry_id(self.session.sketch, geo)
        if gid in self.on:
            self.on.remove(gid)
            shown = False
        else:
            self.on.append(gid)
            shown = True
        self.update()
        log("Curvature Display: %s for curve %d" % ("on" if shown else "off", geo + 1))
        return shown

    def set_values(self, density=None, scale=None):
        if density is not None:
            self.density = model.clamp_density(density)
        if scale is not None:
            self.scale = model.clamp_scale(scale)
        self.update()

    def _splines(self):
        sketch = self.session.sketch
        out = []
        for gid in list(self.on):
            i = _index_of(sketch, gid)
            if i is None or sketch.Geometry[i].TypeId != BSPLINE:
                self.on.remove(gid)  # (deleted, or no spline any more)
                continue
            out.append(i)
        return out

    def combs(self, live=False):
        sketch = self.session.sketch
        out = {}
        for i in self._splines():
            curve = None
            if live:
                points = drawn_polyline(self.session, i)
                if points:
                    curve = model.curve_through(points)
            if curve is None:
                curve = sketch.Geometry[i]
            out[i] = model.comb(curve, self.density, self.scale)
        return out

    # drawing
    def update(self, live=False):
        from . import sketch_mode

        if self.session.closed or sketch_mode.editing_sketch() is not self.session.sketch:
            return
        try:
            from pivy import coin

            combs = self.combs(live) if self.on else {}
            if not combs and not self.placed:
                self.drawn = {}
                return
            root = sketch_mode.edit_root(self.session.view, self.kept_nodes)
            node, parent = sketch_mode.find_node(root, self.NAME)
            if not combs:
                if node is not None and parent is not None:
                    parent.removeChild(node)
                self.drawn = {}
                self.placed = False
                return
            if node is None:
                _coords, parent_root = sketch_mode.find_node(root, "EditCurvesCoordinate")
                if parent_root is None:
                    return
                node = coin.SoSeparator()
                node.setName(self.NAME)
                pick = coin.SoPickStyle()
                pick.style = coin.SoPickStyle.UNPICKABLE
                style = coin.SoDrawStyle()
                style.lineWidth = 1
                # (one colour for the whole comb: the edit curves' own colours are bound per
                # vertex in the scene above, and would colour the teeth)
                binding = coin.SoMaterialBinding()
                binding.value = coin.SoMaterialBinding.OVERALL
                light = coin.SoLightModel()
                light.model = coin.SoLightModel.BASE_COLOR
                color = coin.SoBaseColor()
                color.rgb.setValue(*sketch_mode._rgb(self.COLOR))
                for child in (pick, style, binding, light, color):
                    node.addChild(child)
                for child in (coin.SoCoordinate3(), coin.SoLineSet()):
                    node.addChild(child)
                parent_root.addChild(node)
                self.placed = True
            lines = []
            for found in combs.values():
                lines += [[a, b] for a, b in found["teeth"]]
                lines.append(list(found["tips"]))
            flat = [(x, y, 0.005) for line in lines for x, y in line]
            coords, lineset = node.getChild(5), node.getChild(6)
            coords.point.setValues(0, len(flat), flat)
            coords.point.setNum(len(flat))
            counts = [len(line) for line in lines]
            lineset.numVertices.setValues(0, len(counts), counts)
            lineset.numVertices.setNum(len(counts))
            self.drawn = combs
            self.live = live
        except Exception as exc:
            warn("curvature display: %s" % exc)

    def dragged(self):
        """The left button moves in the view: once FreeCAD has drawn the spline where the
        drag puts it, the comb follows it."""
        if not self.on or self._follow_pending:
            return
        self._follow_pending = True
        QtCore.QTimer.singleShot(0, self._follow)

    def _follow(self):
        self._follow_pending = False
        try:
            if not self.session.closed:
                self.update(live=True)
        except Exception as exc:
            warn("curvature display: %s" % exc)

    def remove(self):
        """The sketch closes: the comb goes (only while the sketch is still open: FreeCAD
        deletes its edit nodes, ours under them, when it closes)."""
        from . import sketch_mode

        try:
            if sketch_mode.editing_sketch() is self.session.sketch:
                root = sketch_mode.edit_root(self.session.view, self.kept_nodes)
                node, parent = sketch_mode.find_node(root, self.NAME)
                if node is not None and parent is not None:
                    parent.removeChild(node)
        except Exception:
            pass
        self.on = []
        self.drawn = {}
        self.placed = False
        close_setup()


def combs_of(session, create=True):
    found = getattr(session, "_curvature_combs", None)
    if found is None and create and session is not None:
        found = Combs(session)
        session._curvature_combs = found
    return found


def drawn_polyline(session, geo):
    """The polyline FreeCAD draws for curve `geo` of the open sketch right now (during a
    drag: where the solver has it, before the sketch's own geometry is set at the release).
    FreeCAD puts every curve (no points) of a layer and kind in one coordinate list, in the
    sketch's order: normal, construction, internal (a helper of another curve) and external
    curves apart (EditModeGeometryCoinConverter: "CurvesCoordinate<layer x 10 + kind>").
    None when it cannot be read."""
    from . import sketch_helpers, sketch_mode

    try:
        sketch = session.sketch
        facades = list(sketch.GeometryFacadeList)

        def where(i):
            f = facades[i]
            layer = sketch_helpers._visual_layer(f)
            layer = layer if 0 <= layer < 3 else 0
            internal = str(getattr(f, "InternalType", "None") or "None") not in ("", "None")
            kind = 2 if internal else (1 if f.Construction else 0)
            return layer, kind

        key = where(geo)
        index = sum(
            1
            for j in range(geo)
            if sketch.Geometry[j].TypeId != "Part::GeomPoint" and where(j) == key
        )
        root = session.view.getSceneGraph()
        number = key[0] * 10 + key[1]
        coords, _p = sketch_mode.find_node(root, "CurvesCoordinate%d" % number)
        lineset, _p = sketch_mode.find_node(root, "CurvesLineSet%d" % number)
        if coords is None or lineset is None:
            return None
        counts = list(lineset.numVertices.getValues(0))
        if index >= len(counts):
            return None
        start = sum(counts[:index])
        points = coords.point.getValues(0)[start : start + counts[index]]
        return [(float(v[0]), float(v[1])) for v in points]
    except Exception as exc:
        warn("curvature display: the drawn spline not read: %s" % exc)
        return None


# -- Setup Curvature Display ----------------------------------------------------------------------
_SETUP = {"dialog": None}


def close_setup():
    dialog = _SETUP.get("dialog")
    _SETUP["dialog"] = None
    if dialog is not None:
        try:
            dialog.close()
        except Exception:
            pass


def open_setup(combs):
    """The CURVATURE DISPLAY box: Density (teeth) and Scale (their length); the comb changes
    at once; OK closes it."""
    close_setup()
    try:
        dialog = QtWidgets.QDialog(Gui.getMainWindow())
        dialog.setObjectName("Fission180CurvatureSetup")
        dialog.setWindowTitle(tr("CURVATURE DISPLAY"))
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        form = QtWidgets.QFormLayout(dialog)
        density = WholeBox(dialog)
        density.setObjectName("Fission180CurvatureDensity")
        density.setRange(*model.DENSITY_RANGE)
        density.setValue(combs.density)
        scale = NumberBox(dialog)
        scale.setObjectName("Fission180CurvatureScale")
        scale.setRange(*model.SCALE_RANGE)
        scale.setSingleStep(0.1)
        scale.setDecimals(2)
        scale.setValue(combs.scale)
        form.addRow(tr("Density", about="how close the lines of a comb stand"), density)
        form.addRow(tr("Scale", about="how long the lines or how strong the colours are"), scale)
        ok = QtWidgets.QPushButton(tr("OK"), dialog)
        ok.setObjectName("Fission180CurvatureOK")
        form.addRow(ok)

        def changed(*_args):
            try:
                combs.set_values(density.value(), scale.value())
            except Exception as exc:
                warn("Curvature Display: %s" % exc)

        density.valueChanged.connect(changed)
        scale.valueChanged.connect(changed)
        ok.clicked.connect(dialog.accept)
        dialog.finished.connect(lambda *_a: _SETUP.update(dialog=None))
        _SETUP["dialog"] = dialog
        dialog.show()
        return dialog
    except Exception as exc:
        warn("Curvature Display: %s" % exc)
        return None


class SketchCurvatureDisplay:
    def GetResources(self):
        return {
            "MenuText": tr("Toggle Curvature Display"),
            "ToolTip": tr("Show or hide the curvature comb of the spline (right-click it in the "
            "sketch)"),
            "Pixmap": ui_icon_path("curvature"),
        }

    def IsActive(self):
        return _session() is not None

    def Activated(self):
        try:
            session = _session()
            if session is None:
                return
            sketch = session.sketch
            geo = at_hand(sketch)
            _AT_HAND.update(sketch=None, found=None)  # (meant once)
            if geo is None:
                geo = _selected_spline(sketch)
            if geo is None:
                from . import commands

                commands.tell(tr("Toggle Curvature Display: right-click a spline in the sketch."))
                return
            combs = combs_of(session)
            if combs.toggle(geo):
                open_setup(combs)
            else:
                close_setup()
        except Exception as exc:
            warn("Toggle Curvature Display: %s" % exc)


COMMANDS = {"Fission180_SketchCurvatureDisplay": SketchCurvatureDisplay}
