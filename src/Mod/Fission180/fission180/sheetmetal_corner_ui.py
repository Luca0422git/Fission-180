# SPDX-License-Identifier: LGPL-2.1-or-later
"""SHEET METAL > MODIFY > Corner Closure, with Fusion's dialog.

Click the Dominant Edge and the Submissive Edge: an edge at the end of each of the two flanges
that meet at a corner (where they face each other). Alignment Symmetric Gap (both close to the
corner's bisector, the Gap between them) or Overlap (the dominant runs over the other's end;
Overlap 0..1 of the thickness, Flip Overlap swaps which), the Gap (the rule's Miter/Rip/Seam
gap unless you set your own), Extend Aligned, and the relief: Trim To Bend (each bend stops
where the other starts), Tear (no cut), or a Round / Square hole of the Relief Size at its
Relief Placement (Intersection, Vertex, or Tangent for a Round). Geometry: sheetmetal_corner.py.
"""

import FreeCAD as App

from . import sheetmetal_bend as sb, sheetmetal_bend_core as core, sheetmetal_corner as sc
from . import ui_icon_path
from . import sheetmetal_bend_panel as smp
from .i18n import tr

ALIGN_ITEMS = [
    (tr("Symmetric Gap"), "symmetric", True, tr("Both flanges close to the corner, the gap between")),
    (tr("Overlap"), "overlap", True, tr("One flange runs over the other's end")),
]
NOT_YET = tr("Not available yet in Fission 180 (docs/fission180/parity/sheet-metal-more.md)")
PLACEMENT_ITEMS = [
    (tr("Intersection"), "intersection", True, tr("Centred where the two bends' centre lines cross")),
    (tr("Tangent"), "tangent", True, tr("Round only: touches the far side of both bends")),
    (tr("Vertex"), "vertex", True, tr("Centred where both bends start (the inner corner)")),
]
TRANSITION_ITEMS = [
    (tr("Trim To Bend"), "trim_to_bend", True, tr("The bends end where they are at the corner")),
    (tr("Smooth", about="bend transition"), "smooth", False, NOT_YET),
    (tr("Straight Line"), "straight_line", False, NOT_YET),
]
RELIEF_ITEMS = [
    (tr("Round", about="shape of a cut-out at a bend"), "round", True, tr("A round hole where the two bends meet (Size: its diameter)")),
    (tr("Square", about="shape of a cut-out at a bend"), "square", True, tr("A square hole where the two bends meet (Size: its side)")),
    (tr("Tear", about="relief shape: no cut, the sheet tears"), "tear", True, tr("No cut: the bends meet at the corner, the gap between them")),
    (tr("Trim To Bend"), "trim_to_bend", True, tr("Each bend stops where the other one starts")),
    (
        tr("Linear Weld"),
        "linear_weld",
        True,
        tr("Closed for welding: the bends meet, their seam straight when laid flat"),
    ),
    (tr("Arc Weld"), "arc_weld", True, tr("Closed for welding: the bends meet on the corner's mitre")),
    (
        tr("Laser Weld"),
        "laser_weld",
        True,
        tr("Like Linear Weld, the seam ending in a round of the gap's size"),
    ),
]


class CornerPanel(smp.SmPanel):
    title = tr("Corner Closure")
    edit_title = tr("Edit Corner Closure")
    icon = "sm_corner_closure"
    BOXES = [
        ("dominant", tr("Dominant Edge"), tr("Select an edge"), False),
        ("submissive", tr("Submissive Edge"), tr("Select an edge"), False),
    ]
    last = None

    def default_options(self):
        opts = sc.default_options()
        try:
            rule = sb.rule_values(self.body)[3]
            opts["gap_value"] = float(rule["miter_gap"])
            opts["relief_value"] = float(rule["corner_relief_2bend_size"])
        except Exception:
            opts["gap_value"] = 1.0
            opts["relief_value"] = 4.0
        opts["use_rule_gap"] = True
        opts["use_rule_relief"] = True
        opts["rule_defaults"] = True  # Fusion's "Use rule defaults" starts on
        return opts

    def build_fields(self):
        self.add_combo("alignment", tr("Alignment"), ALIGN_ITEMS)
        self.add_check("use_rule_gap", tr("Rule Gap"), tr("Use the rule's Miter/Rip/Seam gap"))
        self.add_length("gap_value", tr("Gap"), tr("Space left at the corner"))
        self.add_number("overlap", tr("Overlap"), tr("0 = none, 1 = the full thickness"), 0.0, 1.0, 2)
        self.add_check("flip_overlap", tr("Flip Overlap"), tr("The other flange runs over"))
        self.add_check(
            "extend_aligned",
            tr("Extend Aligned"),
            tr("On: in line with the flanges; off: square toward the other flange"),
        )

        self.add_combo(
            "transition",
            tr("Bend Transition"),
            TRANSITION_ITEMS,
            tr("How the bend zones end at the corner"),
        )
        self.add_check(
            "rule_defaults",
            tr("Use Rule Defaults"),
            tr("The relief's shape, size and placement are the sheet metal rule's 2-bend corner relief"),
        )
        self.add_combo("relief", tr("Relief Shape"), RELIEF_ITEMS, tr("Corner relief"))
        self.add_combo("placement", tr("Relief Placement"), PLACEMENT_ITEMS, tr("Where the relief sits"))
        self.add_check("use_rule_relief", tr("Rule Relief Size"), tr("Use the rule's 2-bend relief size"))
        self.add_length("relief_value", tr("Relief Size"), tr("Round: diameter, Square: side"))
        self.fields_changed("alignment")

    def fields_changed(self, key):
        overlap = self.value("alignment") == "overlap"
        self.show_row("overlap", overlap)
        self.show_row("flip_overlap", overlap)
        self.show_row("gap_value", not self.value("use_rule_gap"))
        own = not self.value("rule_defaults")
        cut = own and self.value("relief") in ("round", "square")
        self.show_row("relief", own)
        self.show_row("placement", cut)
        self.show_row("use_rule_relief", cut)
        self.show_row("relief_value", cut and not self.value("use_rule_relief"))

    def hint(self):
        if not self.picks["dominant"]:
            return tr("Click an edge at the end of the first flange, at the corner.")
        if not self.picks["submissive"]:
            return tr("Click an edge at the end of the other flange, at the same corner.")
        return tr("The corner is closed. Change the alignment or the gap, then OK.")

    def accept_pick(self, box, obj, short):
        if obj is not self.base or not short.startswith("Edge"):
            return False
        thickness = sb.rule_values(self.body)[0]
        try:
            self.measured(sc.end_frame, self.base.Shape, short, thickness)
        except sb.SheetMetalError:
            return False
        other = "submissive" if box == "dominant" else "dominant"
        return not any(s == short for _o, s, _p in self.picks[other])

    def collect(self):
        opts = super().collect()
        opts["gap"] = None if opts.get("use_rule_gap") else float(opts.get("gap_value") or 0.0)
        opts["relief_size"] = (
            None if opts.get("use_rule_relief") else float(opts.get("relief_value") or 0.0)
        )
        return opts

    def check(self, options):
        try:
            options = sc.rule_relief(options, sb.rule_values(self.body)[3])
        except Exception:
            pass
        if options.get("relief") == "square" and options.get("placement") == "tangent":
            raise sb.SheetMetalError(
                tr("Tangent placement is for a Round relief only; use Intersection or Vertex.")
            )
        relief = options.get("relief")
        if relief in sc.CUT_RELIEFS + sc.WELD_CUTS and options.get("alignment") == "overlap":
            raise sb.SheetMetalError(
                tr("An overlapped corner lies over itself when laid flat, so a {relief} relief cannot be "
                "cut there: use Trim To Bend, Tear or Arc Weld, or Symmetric Gap.", relief=dict((key, label) for label, key, _on, _tip in RELIEF_ITEMS).get(relief, relief))
            )
        core.closure_reach(
            options["alignment"], options["gap"] or 0.0, 1.0, float(options.get("overlap", 1.0))
        )

    def _edges(self):
        return self.picks["dominant"][0][1], self.picks["submissive"][0][1]

    def make_feature(self, options):
        dominant, submissive = self._edges()
        return sc.make(self.body, self.base, dominant, submissive, options)

    def apply_feature(self, options):
        dominant, submissive = self._edges()
        sc.apply(self.target, self.base, dominant, submissive, options)
        self.target.touch()

    def read_feature(self, feature):
        base, dominant, submissive, options = sc.read(feature)
        if dominant:
            self.picks["dominant"] = [(base, dominant, None)]
        if submissive:
            self.picks["submissive"] = [(base, submissive, None)]
        options["use_rule_gap"] = options.get("gap") is None
        options["use_rule_relief"] = options.get("relief_size") is None
        options["relief_value"] = (
            float(options["relief_size"])
            if options.get("relief_size") is not None
            else float(sb.rule_values(self.body)[3]["corner_relief_2bend_size"])
        )
        options["gap_value"] = (
            float(feature.Gap)
            if options.get("gap") is not None
            else float(sb.rule_values(self.body)[3]["miter_gap"])
        )
        return options


class ViewProviderCornerClosure(smp.StepViewProvider):
    ICON = "sm_corner_closure"

    def edit(self, obj):
        edit(obj)


def edit(obj):
    smp.edit(CornerPanel, obj)


class CornerCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Corner Closure"),
            "ToolTip": tr("Close the corner where two flanges meet: symmetric gap or overlap"),
            "Pixmap": ui_icon_path("sm_corner_closure"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        smp.start(CornerPanel)


COMMANDS = {"Fission180_SheetMetalCornerClosure": CornerCommand}
EDITORS = {"Fission180::" + sc.KIND: edit}
smp.register_kinds(
    {sc.KIND: (tr("Corner Closure"), "sm_corner_closure")},
    {sc.KIND: [("Gap", tr("Gap")), ("Overlap", tr("Overlap"))]},
)
