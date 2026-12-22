# SPDX-License-Identifier: LGPL-2.1-or-later
"""Commands of the SKETCH tab's remaining Fusion tools (outline 7.5): the drawing tools
Fission 180 draws itself (sketch_draw_tools.py), Trim / Extend / Break
(sketch_modify_tools.py), the Collinear / Concentric / Midpoint / Curvature constraints
(sketch_constrain_tools.py) and Project to Surface (sketch_project_tool.py).

Every command says next to the mouse when it cannot start (no sketch open)."""

import FreeCAD as App

from . import sketch_constrain_tools as constrain
from . import sketch_draw_tools as tools
from . import sketch_modify_tools as modify
from . import sketch_cross_tools as cross
from . import sketch_project_tool as project
from . import ui_icon_path, warn


class _ToolCommand:
    title = ""
    tip = ""
    icon = ""
    tool = None  # the sketch_draw.DrawTool subclass to run

    def GetResources(self):
        res = {"MenuText": self.title, "ToolTip": self.tip}
        if self.icon:
            res["Pixmap"] = ui_icon_path(self.icon)
        return res

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            from . import sketch_draw

            sketch_draw.run(self.tool)
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))


def _command(tool, icon, tip):
    return type(
        "Command_" + tool.__name__,
        (_ToolCommand,),
        {"title": tool.title, "tip": tip, "icon": icon, "tool": tool},
    )


COMMANDS = {
    "Fission180_SketchMidpointLine": _command(
        tools.MidpointLine,
        "sk_line_mid",
        "A line drawn out both ways from its middle: click the middle, then an end "
        "(or type the length and angle)",
    ),
    "Fission180_SketchRectangle3Point": _command(
        tools.ThreePointRectangle,
        "sk_rect_3pt",
        "A rectangle at any angle: click two corners (one side), then the width (or type "
        "the length, angle and width)",
    ),
    "Fission180_SketchCircle2Point": _command(
        tools.TwoPointCircle,
        "sk_circle_2pt",
        "A circle across two points: click both ends of the diameter",
    ),
    "Fission180_SketchCircle2Tangent": _command(
        tools.TwoTangentCircle,
        "sk_circle_2tan",
        "A circle touching two lines: click the lines, then the side (or type the radius)",
    ),
    "Fission180_SketchCircle3Tangent": _command(
        tools.ThreeTangentCircle,
        "sk_circle_3tan",
        "A circle touching three lines: click them, then click near the circle you want",
    ),
    "Fission180_SketchTangentArc": _command(
        tools.TangentArc,
        "sk_arc_tangent",
        "An arc that continues a line or arc smoothly: click its end, then the arc's end",
    ),
    "Fission180_SketchPolygonEdge": _command(
        tools.EdgePolygon,
        "sk_poly_edge",
        "A polygon from one edge: click the edge's two ends, then the side it goes to",
    ),
    "Fission180_SketchSlotCenter": _command(
        tools.CenterToCenterSlot,
        "sk_slot_cc",
        "A slot from the centres of its ends: click both centres, then the width",
    ),
    "Fission180_SketchSlotOverall": _command(
        tools.OverallSlot,
        "sk_slot_overall",
        "A slot from its overall length: click both ends, then the width",
    ),
    "Fission180_SketchSlotCenterPoint": _command(
        tools.CenterPointSlot,
        "sk_slot_cp",
        "A slot around its middle: click the middle, then one end's centre, then the width",
    ),
    "Fission180_SketchSlotArc3Point": _command(
        tools.ThreePointArcSlot,
        "sk_slot_arc3",
        "A curved slot: click both end centres, a point on its centre arc, then the width",
    ),
    "Fission180_SketchConic": _command(
        tools.ConicCurve,
        "sk_conic",
        "A conic curve: click the start, the end and the apex, then shape it with rho",
    ),
    "Fission180_SketchProjectToSurface": _command(
        project.ProjectToSurface,
        "sk_project",
        "Project sketch curves or edges onto faces of the part (as 3D curves)",
    ),
    "Fission180_SketchIntersectionCurve": _command(
        cross.IntersectionCurve,
        "sk_intersection_curve",
        "The curve in space where a sketch curve meets faces, a plane or a curve of another sketch",
    ),
    "Fission180_SketchSpunProfile": _command(
        cross.SpunProfile,
        "sk_spun",
        "The outline a body sweeps when it is spun about an axis, as curves of the sketch",
    ),
    "Fission180_SketchTrim": _command(
        modify.Trim,
        "sk_trim",
        "Remove the piece of a curve between the curves crossing it: click it, or press "
        "and drag across several (T)",
    ),
    "Fission180_SketchExtend": _command(
        modify.Extend,
        "sk_extend",
        "Extend a line or arc to the next curve it meets: click near its end",
    ),
    "Fission180_SketchBreak": _command(
        modify.Break, "sk_break", "Break a curve where other curves cross it: click it"
    ),
    "Fission180_SketchCollinear": _command(
        constrain.Collinear, "c_collinear", "Put two lines on one line: click them"
    ),
    "Fission180_SketchConcentric": _command(
        constrain.Concentric,
        "c_concentric",
        "Give two circles, arcs or ellipses the same centre: click them",
    ),
    "Fission180_SketchMidpoint": _command(
        constrain.Midpoint,
        "c_midpoint",
        "Put a point at the middle of a line or arc: click the point, then the line",
    ),
    "Fission180_SketchCurvature": _command(
        constrain.Curvature,
        "c_smooth",
        "Join a spline smoothly to a curve (curvature): click the spline, then the curve",
    ),
}
