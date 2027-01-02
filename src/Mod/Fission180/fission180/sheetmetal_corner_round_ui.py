# SPDX-License-Identifier: LGPL-2.1-or-later
"""SHEET METAL > MODIFY > Fillet / Chamfer: Fusion's sheet metal Fillet and Chamfer (Sep 2026).

Only the edges that run straight through the sheet's thickness (a plate's corners) light up
and can be picked, so the part can still be laid flat. Fillet takes radius sets: pick corners,
set the radius, press "+ New Set" to start another set with its own radius (Fusion's sets);
Chamfer takes a distance. On a body that is not sheet metal the commands open the SOLID
Fillet / Chamfer instead (the same buttons as Fusion's MODIFY menu repeat for solids).
Geometry: sheetmetal_corner_round.py.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, design_units, pickpanel, sheetmetal, sheetmetal_bend as sb
from . import sheetmetal_corner_round as sr
from . import ui_icon_path, warn
from . import sheetmetal_bend_panel as smp
from .compat import QtWidgets
from .i18n import tjoin, tr, trn


class RoundPanel(smp.SmPanel):
    title = tr("Sheet Metal Fillet")
    edit_title = tr("Edit Sheet Metal Fillet")
    icon = "sm_fillet"
    KIND = "fillet"
    BOXES = [("edges", tr("Edges"), tr("Select corners"), True)]
    last = None

    def default_options(self):
        return {"value": design_units.start_length(2.0, self.doc)}

    def build_fields(self):
        if self.KIND == "fillet":
            self.add_length("value", tr("Radius"), tr("Radius of the corners in this set"))
        else:
            self.add_length("value", tr("Distance"), tr("Distance of the corners in this set"))
        self.sets_label = QtWidgets.QLabel("")
        self.sets_label.setWordWrap(True)
        self.layout.addRow(self.sets_label)
        if self.KIND == "fillet":
            self.new_set = QtWidgets.QPushButton(tr("+ New Set"))
            self.new_set.setToolTip(tr("Keep these corners with their radius and pick another set"))
            self.new_set.clicked.connect(self._new_set)
            self.layout.addRow(self.new_set)
        if not hasattr(self, "sets"):
            self.sets = []
        self._show_sets()

    def _show_sets(self):
        lines = []
        for i, entry in enumerate(self.sets, start=1):
            lines.append(
                trn(
                    "Set {number}: {n} corner, {size} mm",
                    "Set {number}: {n} corners, {size} mm",
                    len(entry["edges"]),
                    number=i,
                    size="%.4g" % entry["value"],
                )
            )
        if lines:
            lines.append(tr("Set {number}: being picked", number=len(self.sets) + 1))
        self.sets_label.setText(tjoin("\n", lines))

    def _new_set(self, *_):
        try:
            if self._closed or not self.picks["edges"]:
                return
            self.sets.append(
                {
                    "edges": [s for _o, s, _p in self.picks["edges"]],
                    "value": float(self.value("value")),
                }
            )
            self.picks["edges"] = []
            self._sync()
            self._picks_updated(schedule=False)
            self._show_sets()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def all_sets(self):
        sets = [dict(s) for s in getattr(self, "sets", [])]
        if self.picks["edges"]:
            sets.append(
                {
                    "edges": [s for _o, s, _p in self.picks["edges"]],
                    "value": float(self.value("value")),
                }
            )
        return sets

    def ready(self):
        return bool(self.all_sets())

    def hint(self):
        if not self.picks["edges"] and not getattr(self, "sets", []):
            return tr("Click the plate's corners (the short edges through the sheet's thickness).")
        return tr("Click more corners, or a picked one to drop it.")

    def accept_pick(self, box, obj, short):
        if obj is not self.base or not short.startswith("Edge"):
            return False
        for entry in getattr(self, "sets", []):
            if short in entry["edges"]:
                return False
        thickness = sb.rule_values(self.body)[0]
        return not self.measured(sr.thickness_edge, self.base.Shape, short, thickness)

    def check(self, options):
        for entry in self.all_sets():
            if entry["value"] <= 0:
                raise sb.SheetMetalError(
                    tr("The radius must be more than 0.")
                    if self.KIND == "fillet"
                    else tr("The distance must be more than 0.")
                )

    def make_feature(self, options):
        return sr.make(self.body, self.base, self.KIND, self.all_sets())

    def apply_feature(self, options):
        sr.apply(self.target, self.base, self.all_sets())
        self.target.touch()

    def read_feature(self, feature):
        base, _kind, sets = sr.read(feature)
        self.sets = [dict(s) for s in sets[:-1]]
        last = sets[-1] if sets else {"edges": [], "value": 2.0}
        self.picks["edges"] = [(base, n, None) for n in last["edges"]]
        return {"value": last["value"]}

    # -- the size arrow ---------------------------------------------------------------------
    def fields_changed(self, key):
        if key == "value":
            self.after_preview()

    def after_preview(self):
        try:
            self._make_arrow()
        except Exception as exc:
            warn("%s arrow unavailable: %s" % (self.title, exc))

    def _make_arrow(self):
        """A blue arrow on the corner being picked, pointing into the plate along the
        corner's bisector: drag it for the radius (distance), with its value box."""
        import Part

        if self._closed:
            return
        arrow = self.handles.get("value")
        if arrow is not None:
            try:
                if arrow.busy():
                    return
            except Exception:
                pass
            arrow.remove()
            self.handles.pop("value", None)
        if not self.picks["edges"] or self.base is None:
            return
        shape = self.base.Shape
        edge = shape.getElement(self.picks["edges"][0][1])
        outward = App.Vector()
        for face in shape.ancestorsOfType(edge, Part.Face):
            if sb.is_plane(face):
                outward += sb.plane_normal(face)
        if outward.Length < 1e-9:
            return
        into = sb.unit(outward) * -1.0
        place = self.body.getGlobalPlacement()
        origin = place.multVec(edge.CenterOfMass)
        direction = place.Rotation.multVec(into)
        size = max(3.0, min(shape.BoundBox.DiagonalLength * 0.06, 12.0))
        handle = pickpanel.Arrow(
            origin,
            direction,
            float(self.value("value")),
            size * 2.2,
            on_drag=self._dragged,
            on_release=self._dragged,
        )
        self.handles["value"] = handle
        field = self.fields["value"]
        self.value_boxes.attach(handle, "value", lambda: field.widget.text(), self._typed)

    def _dragged(self, distance):
        if self._closed:
            return
        self.set_value("value", max(0.1, round(float(distance), 2)))
        self.schedule()

    def _typed(self, text):
        if self._closed:
            return
        field = self.fields["value"]
        try:
            field.take(field.parse(text))
        except Exception:
            pass
        self.schedule()


class ChamferPanel(RoundPanel):
    title = tr("Sheet Metal Chamfer")
    edit_title = tr("Edit Sheet Metal Chamfer")
    icon = "sm_chamfer"
    KIND = "chamfer"
    last = None


class ViewProviderRound(smp.StepViewProvider):
    ICON = "sm_fillet"

    def getIcon(self):
        from . import ui_icon_path as path

        try:
            if sr.kind_of(self.Object) == "chamfer":
                return path("sm_chamfer")
        except Exception:
            pass
        return path("sm_fillet")

    def edit(self, obj):
        edit(obj)


def edit(obj):
    smp.edit(ChamferPanel if sr.kind_of(obj) == "chamfer" else RoundPanel, obj)


def _start(panel_class, solid_commands):
    """The sheet metal dialog on a sheet metal body; on a solid body, the SOLID command."""
    try:
        preferred = pickpanel.selected_body() or commands.active_body()
        if preferred is not None and not sheetmetal.is_sheet_metal_body(preferred):
            for name in solid_commands:
                if name in Gui.listCommands():
                    Gui.runCommand(name)
                    return
        smp.start(panel_class)
    except Exception as exc:
        warn("%s could not start: %s" % (panel_class.title, exc))


class FilletCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Fillet"),
            "ToolTip": tr("Round the corners of sheet metal plates (only the edges through the "
            "thickness, so the part still lays flat); on a solid body, the SOLID Fillet"),
            "Pixmap": ui_icon_path("sm_fillet"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        _start(RoundPanel, ("Fission180_Fillet", "PartDesign_Fillet"))


class ChamferCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Chamfer"),
            "ToolTip": tr("Chamfer the corners of sheet metal plates (only the edges through the "
            "thickness); on a solid body, the SOLID Chamfer"),
            "Pixmap": ui_icon_path("sm_chamfer"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        _start(ChamferPanel, ("Fission180_Chamfer", "PartDesign_Chamfer"))


COMMANDS = {
    "Fission180_SheetMetalFillet": FilletCommand,
    "Fission180_SheetMetalChamfer": ChamferCommand,
}
EDITORS = {"Fission180::" + sr.KIND_FILLET: edit, "Fission180::" + sr.KIND_CHAMFER: edit}
smp.register_kinds(
    {sr.KIND_FILLET: (tr("Fillet"), "sm_fillet"), sr.KIND_CHAMFER: (tr("Chamfer"), "sm_chamfer")},
    {sr.KIND_FILLET: [("Size", tr("Radius"))], sr.KIND_CHAMFER: [("Size", tr("Distance"))]},
)
