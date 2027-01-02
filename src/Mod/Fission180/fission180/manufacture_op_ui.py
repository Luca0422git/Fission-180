# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialog of every MANUFACTURE operation (Face, 2D Adaptive Clearing, 2D Pocket, 2D
Contour, Slot, Trace, Engrave, 2D Chamfer, Bore, Circular, Drill, and the 3D Adaptive / Pocket
Clearing, Parallel, Contour, Scallop, Pencil, Spiral, Radial), with Fusion's five tabs:

- **Tool**: Select (the Tool Library), coolant, and the speeds and feeds, filled from the
  tool's cutting data when a tool is picked and free to change for this operation.
- **Geometry**: what to machine, picked on the model: faces (a pocket's floor, the part's
  bottom), edges (a click takes the whole closed loop at that height: chain selection),
  the round faces of holes (Select Same Diameter adds every hole of that size); for 2D
  Contour the holding Tabs (shape, width, height, by distance or a number per contour).
- **Heights**: Clearance, Retract, Feed, Top and Bottom, each "from" a reference (stock top,
  model top, the selection, another height...) plus an offset; the five are drawn as
  coloured planes over the stock and their Z is shown beside each row.
- **Passes**: what the strategy needs: stepover or optimal load, Multiple Depths with the
  maximum stepdown, Stock to Leave, the cut direction, the drilling cycle, the chamfer...
- **Linking**: lead-in / lead-out, the ramp into the material, Keep Tool Down.

OK keeps the operation (one undo step) and generates its toolpath in the background, which
is then drawn on the model. What cannot be made says why in the dialog: no tool, nothing
picked, a tool of the wrong kind, heights out of order.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, design_units, log, warn
from . import manufacture_core as core
from . import manufacture_curves
from . import manufacture_panels as panels
from . import manufacture_thread as thread_mill
from .compat import QtCore, QtWidgets
from .i18n import known_text, tjoin, tr, trn

GEOMETRY = 0
HEIGHTS_TAB = 2  # (Tool, Geometry, Heights, Passes, Linking)
TABS = 1  # the selection box that takes the clicks for tabs "At points"
ENTRY = 2  # the one for 2D Contour's Entry Positions (Linking tab)
CENTER = 3  # the one for the middle of Spiral and Radial
POINTS = (TABS, ENTRY, CENTER)  # (a click in these is a place, not a face or an edge)
LAST_TOOL = {}  # tool type group -> the tool picked last (new operations start with it)

# field key -> (label, how it is edited, tool tip). "mm": a length; "deg"; "int"; "s";
# "tick"; a tuple of (key, title[, built]) rows: a drop-down.
PASS_FIELDS = {
    "tolerance": (
        tr("Tolerance"),
        "mm",
        tr(
            "How closely the toolpath follows the model: curves are cut as short moves that stay "
            "within this distance (smaller: smoother, more moves, slower to compute)"
        ),
    ),
    "direction": (
        tr("Sideways Compensation"),
        core.DIRECTIONS,
        tr("Climb milling is the usual choice on a CNC machine"),
    ),
    "compensation": (
        tr("Compensation Type"),
        tuple((k, t, b) for k, t, b in core.COMPENSATIONS),
        tr(
            "In computer: the toolpath is already moved by the tool's radius. In control: the "
            "program follows the part's edge and the machine moves the tool out by the radius in "
            "its D register (G41 / G42; LinuxCNC, Mach3 / Mach4, Fanuc). Wear / Inverse wear: the "
            "toolpath is moved by the radius and the machine takes off only the wear in its D "
            "register"
        ),
    ),
    "stepover": (tr("Maximum Stepover"), "mm", tr("How far the passes are apart")),
    "cusp_height": (
        tr("Cusp Height"),
        "mm",
        tr(
            "How high the ridges between the passes may be. It goes with the Maximum Stepover: "
            "change one and the other follows"
        ),
    ),
    "order": (
        tr("Order"),
        core.ORDERS,
        tr("Outside In: from the edge to the middle. Inside Out: from the middle to the edge"),
    ),
    "angular_step": (tr("Angular Step"), "deg", tr("The angle from one pass to the next")),
    "inner_limit": (
        tr("Inner Limit"),
        "mm",
        tr(
            "Nothing is cut nearer to the center than this. Close to it the passes run into each "
            "other"
        ),
    ),
    "outer_limit": (
        tr("Outer Limit"),
        "mm",
        tr("Nothing is cut further from the center than this. 0: as far as the part goes"),
    ),
    "bitangency": (
        tr("Bitangency Angle"),
        "deg",
        tr(
            "How sharp a corner must be to be cut: the angle between the two sides the tool touches. "
            "Smaller: shallower corners too"
        ),
    ),
    "overthickness": (
        tr("Overthickness"),
        "mm",
        tr(
            "Look for corners with a tool this much thicker: finds the rounded corners the tool just "
            "fits into"
        ),
    ),
    "pencil_stepovers": (
        tr("Number of Stepovers"),
        "int",
        tr("Passes beside the corner on each side, the furthest first"),
    ),
    "optimal_load": (tr("Optimal Load"), "mm", tr("The width of cut the adaptive passes keep")),
    "multiple_depths": (tr("Multiple Depths"), "tick", tr("Cut down in several steps")),
    "stepdown": (tr("Maximum Roughing Stepdown"), "mm", tr("The deepest one step goes")),
    "even_stepdowns": (
        tr("Use Even Stepdowns"),
        "tick",
        tr("Steps of one depth, none thinner at the end"),
    ),
    "roughing_passes": (
        tr("Roughing Passes"),
        "tick",
        tr("Passes further off the contour, cut first: a wider slot, or more stock taken away"),
    ),
    "roughing_stepover": (
        tr("Maximum Stepover"),
        "mm",
        tr("How far the roughing passes are apart"),
    ),
    "roughing_count": (
        tr("Number of Stepovers"),
        "int",
        tr("How many roughing passes further off"),
    ),
    "finish_final": (
        tr("Finish Only at Final Depth"),
        "tick",
        tr(
            "The steps leave the Finishing Stepover on the wall; then the finishing pass goes round "
            "once at the full depth: no lines on the wall. The tool's flutes must reach that deep"
        ),
    ),
    "finishing_passes": (
        tr("Number of Finishing Passes"),
        "int",
        tr("Extra passes along the contour, each closer"),
    ),
    "finishing_stepover": (
        tr("Finishing Stepover"),
        "mm",
        tr("What each finishing pass takes off"),
    ),
    "stock_to_leave": (
        tr("Stock to Leave"),
        "tick",
        tr("Leave material for a finishing operation"),
    ),
    "radial_stock": (tr("Radial Stock to Leave"), "mm", tr("Left on the walls")),
    "axial_stock": (tr("Axial Stock to Leave"), "mm", tr("Left on the floor")),
    "pass_angle": (tr("Pass Direction"), "deg", tr("The angle of the passes from the X axis")),
    "pass_extension": (tr("Pass Extension"), "mm", tr("How far the passes run past the stock")),
    "both_ways": (tr("Both Ways"), "tick", tr("Cut in both directions (zig-zag)")),
    "sideways": (
        tr("Sideways Compensation"),
        tuple((k, t, True) for k, t in core.SIDEWAYS),
        tr(
            "Center: the tool's middle runs on the curve. Left or Right: the tool runs beside it, "
            "touching it, seen along the cut"
        ),
    ),
    "chamfer_width": (tr("Chamfer Width"), "mm", tr("The width of the chamfer that is cut")),
    "chamfer_tip_offset": (
        tr("Chamfer Tip Offset"),
        "mm",
        tr("How far the tool's tip goes below the chamfer"),
    ),
    "cycle": (
        tr("Cycle Type"),
        tuple((k, t, b) for k, t, b in core.DRILL_CYCLES),
        tr("How the drill goes in and out"),
    ),
    "peck_depth": (tr("Pecking Depth"), "mm", tr("How deep each peck goes")),
    "dwell": (tr("Dwelling Period"), "s", tr("How long the tool waits at the bottom")),
    "tip_through": (
        tr("Drill Tip Through Bottom"),
        "tick",
        tr("Go deep enough for the full diameter to come out"),
    ),
    "break_through": (tr("Break-Through Depth"), "mm", tr("How far past the bottom")),
    "pitch": (tr("Pitch"), "mm", tr("How far the helix goes down in one turn")),
    "v_carve": (
        tr("V-Carve"),
        "tick",
        tr(
            "Carve the areas inside the picked outlines with a chamfer mill: deep where they are "
            "wide, up to the surface in sharp corners. Off: the tip follows the lines at the "
            "Bottom Height"
        ),
    ),
    "thread": (
        tr("Thread"),
        tuple(thread_mill.choices()),
        tr(
            "The thread to cut. From the hole or boss: the standard thread whose tap drill the hole "
            "is, or whose diameter the boss has"
        ),
    ),
    "hand": (tr("Threading Hand"), thread_mill.HANDS, tr("Right hand: the usual thread")),
    "thread_pitch": (tr("Thread Pitch"), "mm", tr("From one turn of the thread to the next")),
    "pitch_diameter_offset": (
        tr("Pitch Diameter Offset"),
        "mm",
        tr(
            "The thread's major diameter less its minor diameter: twice how deep the tool cuts "
            "into the picked face"
        ),
    ),
    "thread_passes": (tr("Number of Passes"), "int", tr("Times round, each a little deeper")),
    "thread_stepover": (
        tr("Stepover"),
        "mm",
        tr(
            "How much deeper each pass goes than the one before. 0: every pass takes the same amount"
        ),
    ),
    "repeat_finish": (
        tr("Repeat Finishing Pass"),
        "tick",
        tr("Go round once more at full depth: takes off what a bending tool left"),
    ),
    "multiple_threads": (
        tr("Do Multiple Threads"),
        "tick",
        tr("Several threads side by side: a nut moves further with each turn"),
    ),
    "thread_starts": (
        tr("Number of Threads"),
        "int",
        tr("How many. Each turn climbs the pitch times this number"),
    ),
}
LINK_FIELDS = {
    "lead_in": (tr("Lead-In (Entry)"), "tick", tr("Come onto the contour along an arc")),
    "lead_out": (tr("Lead-Out (Exit)"), "tick", tr("Leave the contour along an arc")),
    "lead_radius": (tr("Lead Radius"), "mm", tr("The radius of the lead arcs")),
    "lead_sweep": (
        tr("Lead Sweep"),
        "deg",
        tr("How far round the lead arcs turn (90: a quarter circle)"),
    ),
    "lead_linear": (
        tr("Linear Lead-In Distance"),
        "mm",
        tr(
            "A straight move before the lead-in arc and after the lead-out arc (with compensation "
            "in the control the machine moves the tool out along it: at least the tool's radius)"
        ),
    ),
    "ramp": (tr("Ramp Type"), core.RAMPS, tr("How the tool goes down into the material")),
    "ramp_angle": (tr("Ramping Angle"), "deg", tr("How steep the ramp or helix is")),
    "helix_diameter": (
        tr("Helical Ramp Diameter"),
        "mm",
        tr("The widest helix the tool may make going down"),
    ),
    "keep_down": (
        tr("Keep Tool Down"),
        "tick",
        tr("Cross what is already cut without retracting (faster; watch the first run)"),
    ),
}
_DEPTHS = ["multiple_depths", "stepdown", "even_stepdowns"]
_STOCK = ["stock_to_leave", "radial_stock", "axial_stock"]
PASSES = {
    "face": ["tolerance", "pass_angle", "pass_extension", "stepover", "both_ways"] + _DEPTHS,
    # (no direction: FreeCAD's Adaptive always climb mills, core.CLIMB_ONLY)
    "adaptive2d": ["tolerance", "optimal_load"] + _DEPTHS + _STOCK,
    "pocket2d": [
        "tolerance",
        "direction",
        "stepover",
        "finishing_passes",
        "finishing_stepover",
        "repeat_finish",
    ]
    + _DEPTHS
    + ["finish_final"]
    + _STOCK,
    "contour2d": [
        "tolerance",
        "direction",
        "compensation",
        "roughing_passes",
        "roughing_stepover",
        "roughing_count",
        "finishing_passes",
        "finishing_stepover",
        "repeat_finish",
    ]
    + _DEPTHS
    + ["finish_final", "stock_to_leave", "radial_stock"],
    "slot": ["tolerance"] + _DEPTHS,
    "trace": ["tolerance", "sideways"] + _DEPTHS,
    "engrave": ["v_carve", "tolerance"] + _DEPTHS,
    "chamfer2d": ["tolerance", "direction", "chamfer_width", "chamfer_tip_offset"],
    "thread": [
        "thread",
        "hand",
        "thread_pitch",
        "pitch_diameter_offset",
        "thread_passes",
        "thread_stepover",
        "repeat_finish",
        "multiple_threads",
        "thread_starts",
        "direction",
    ],
    "bore": ["tolerance", "direction", "pitch", "stock_to_leave", "radial_stock"],
    "circular": ["tolerance", "direction", "pitch", "stepover", "stock_to_leave", "radial_stock"],
    "drill": ["cycle", "peck_depth", "dwell", "tip_through", "break_through"],
    "adaptive3d": ["tolerance", "optimal_load"] + _DEPTHS + _STOCK,
    "pocket3d": ["tolerance", "direction", "stepover"] + _DEPTHS + _STOCK,
    "parallel": ["tolerance", "pass_angle", "stepover", "both_ways", "direction"]
    + ["multiple_depths", "stepdown", "stock_to_leave", "axial_stock"],
    "contour3d": ["tolerance", "direction", "stepdown"],
    "scallop": ["tolerance", "order", "direction", "stepover", "cusp_height"] + _STOCK,
    "pencil": ["tolerance", "bitangency", "overthickness", "pencil_stepovers", "stepover"] + _STOCK,
    "spiral": ["tolerance", "order", "direction", "stepover", "inner_limit", "outer_limit"]
    + _STOCK,
    "radial": ["tolerance", "angular_step", "order", "both_ways", "direction"]
    + ["inner_limit", "outer_limit"]
    + _STOCK,
}
LINKING = {
    "face": [],
    "adaptive2d": ["ramp_angle", "helix_diameter", "keep_down"],
    "pocket2d": ["ramp", "ramp_angle", "helix_diameter", "keep_down"],
    "contour2d": [
        "lead_in",
        "lead_out",
        "lead_radius",
        "lead_sweep",
        "lead_linear",
        "ramp",
        "ramp_angle",
    ],
    "slot": ["ramp", "ramp_angle"],
    "trace": ["ramp", "ramp_angle"],
    "engrave": [],
    "chamfer2d": [],
    "thread": [],
    "bore": [],
    "circular": [],
    "drill": ["keep_down"],
    "adaptive3d": ["ramp_angle", "helix_diameter", "keep_down"],
    "pocket3d": ["ramp", "ramp_angle", "keep_down"],
    "parallel": [],
    "contour3d": [],
    "scallop": [],
    "pencil": [],
    "spiral": [],
    "radial": [],
}
FEED_FIELDS = (
    ("spindle_speed", tr("Spindle Speed"), " rpm", 1, 200000),
    ("cutting_feed", tr("Cutting Feedrate"), " mm/min", 1, 100000),
    ("leadin_feed", tr("Lead-In Feedrate"), " mm/min", 1, 100000),
    ("ramp_feed", tr("Ramp Feedrate"), " mm/min", 1, 100000),
    ("plunge_feed", tr("Plunge Feedrate"), " mm/min", 1, 100000),
)
# what a dependent field needs to be on to matter
NEEDS = {
    "stepdown": "multiple_depths",
    "radial_stock": "stock_to_leave",
    "axial_stock": "stock_to_leave",
    "break_through": "tip_through",
    "even_stepdowns": "multiple_depths",
    "finish_final": "multiple_depths",
    "roughing_stepover": "roughing_passes",
    "roughing_count": "roughing_passes",
    "thread_starts": "multiple_threads",
}


def _cam():
    from . import manufacture

    return manufacture


def _ui():
    from . import manufacture_ui

    return manufacture_ui


def _swatch(color):
    label = QtWidgets.QLabel("  ")
    label.setFixedWidth(14)
    label.setStyleSheet(
        "background: rgb(%d, %d, %d); border-radius: 3px;" % tuple(int(255 * c) for c in color)
    )
    return label


def _round_center(obj, short):
    """The middle of a clicked circle, round face or flat round face, or None."""
    try:
        element = obj.Shape.getElement(short)
        if short.startswith("Face") and element.Surface.TypeId == "Part::GeomPlane":
            rim = element.OuterWire.Edges
            element = rim[0]
            short = "Edge" if len(rim) == 1 else ""  # (a disc: the middle of its rim)
            if not short:
                return None
        round_ = element.Surface if short.startswith("Face") else element.Curve
        middle = getattr(round_, "Center", None)
        return tuple(middle) if middle is not None else None
    except Exception:
        return None  # (a straight edge, a free-form face: the point that was clicked)


class OpPanel(panels.CamPanel):
    icon = "cam_contour2d"
    last = None

    def __init__(self, doc, setup, kind, op=None):
        info = core.op_info(kind)
        self.title = info["title"]
        self.icon = "cam_" + kind
        super().__init__(
            doc, (tr("Edit {operation}", operation=op.Label)) if op is not None else info["title"]
        )
        OpPanel.last = self
        cam = _cam()
        self.kind = kind
        self.info_ = info
        self.editing = op is not None
        self.hides_paths = not self.editing  # (manufacture_ui.refresh_view)
        self.made = None
        if setup is None:  # Fusion makes the first setup by itself
            setup = cam.create_setup(doc)
            _ui().STATE["active"][doc.Name] = setup.Name
        self.setup = setup
        if op is None:
            options = {}
            tool = _default_tool(doc, info)
            if tool is not None:
                options["tool"] = tool
            op = cam.add_operation(setup, kind, [], options)
        self.op = op
        data = cam.op_data(op)
        self.options = data["options"]
        self.tool = self.options.get("tool")
        self.setup_bodies = {b.Name for b in cam.models(setup)}
        self.box_picks[GEOMETRY] = list(cam.op_picks(op))
        self.form.setObjectName("Fission180CamOpPanel")
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("Fission180CamOpTabs")
        # (all five in sight: with the theme's 14 px the last one was behind an arrow)
        self.tabs.tabBar().setStyleSheet("QTabBar::tab { padding: 6px 9px; }")
        self.layout.addRow(self.tabs)
        self.rows = {}  # field key -> (label widget, field widget)
        self.z_labels = {}
        self._tool_tab()
        self._geometry_tab()
        self._heights_tab()
        self._passes_tab()
        self._linking_tab()
        self.finish_layout()
        self.start_picking()
        if GEOMETRY in self.boxes:  # (the 3D strategies machine the whole model: no box)
            self.box_text(GEOMETRY)
        self._show_rows()
        if info["geometry"]:
            self.activate(GEOMETRY)
            if not self.editing and self.tool is not None:
                self.tabs.setCurrentIndex(1)
        else:
            self.activate(None)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.schedule()

    # -- the tabs --------------------------------------------------------------------------
    def _page(self, title):
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, title)
        return form

    def _tool_tab(self):
        form = self._page(tr("Tool"))
        self.tool_button = QtWidgets.QPushButton(tr("Select..."))
        self.tool_button.setObjectName(panels.PREFIX + "tool_select")
        self.tool_button.setToolTip(tr("Pick the tool from the Tool Library"))
        self.tool_button.clicked.connect(self._pick_tool)
        form.addRow(tr("Tool"), self.tool_button)
        self.tool_text = QtWidgets.QLabel("")
        self.tool_text.setObjectName(panels.PREFIX + "tool_text")
        self.tool_text.setWordWrap(True)
        form.addRow(self.tool_text)
        coolant = self.options.get("coolant") or (self.tool or {}).get("cutting", {}).get(
            "coolant", "disabled"
        )
        form.addRow(
            tr("Coolant"), self.choice("coolant", [(t, k) for k, t in core.COOLANTS], coolant)
        )
        form.addRow(QtWidgets.QLabel(tr("Feed & Speed")))
        preset = self.choice(
            "preset",
            core.preset_choices(self.tool),
            (self.tool or {}).get("preset") or core.CUSTOM_PRESET,
            tr(
                "What is being cut: fills the speeds, feeds, stepdown and stepover for this tool, "
                "as far as the setup's machine reaches. Starting values, on the careful side: "
                "listen to the first cut"
            ),
        )
        save = QtWidgets.QPushButton(tr("Save..."))
        save.setObjectName(panels.PREFIX + "preset_save")
        save.setToolTip(
            tr(
                "Keep the speeds, feeds, stepdown and stepover of this operation as a preset of the "
                "tool, to pick them again"
            )
        )
        save.clicked.connect(lambda *_a: self.save_preset())
        preset.setMinimumContentsLength(4)  # (beside Save..., in a dialog of the usual width)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(preset, 1)
        row.addWidget(save)
        form.addRow(tr("Preset"), row)
        feeds = core.feeds(self.options) if self.tool else self._some_tool()["cutting"]
        for key, label, suffix, low, high in FEED_FIELDS:
            form.addRow(
                label,
                self.plain_number(
                    "feed_" + key, self._feed(key, feeds), low, high, suffix=suffix, step=10
                ),
            )
        self.derived = QtWidgets.QLabel("")
        self.derived.setObjectName(panels.PREFIX + "feed_derived")
        form.addRow(self.derived)
        self._tool_shown()

    def _geometry_tab(self):
        form = self._page(tr("Geometry"))
        info = self.info_
        geometry = self.options["geometry"]
        if self.kind in core.CENTER_KINDS:
            self.center_points = [list(p) for p in geometry["center"]]
            box = self.selection_box(
                CENTER, "center", tr("The part's middle"), kinds=("edges", "faces")
            )
            box.widget.setToolTip(
                tr(
                    "Click where the middle of the passes is. On a circle or a round face: its "
                    "center. The X goes back to the middle of the part"
                )
            )
            self._row(form, "center", tr("Center Point"), box.widget)
            self._points_text(CENTER)
        if self.kind in core.BOUNDARY_KINDS:
            self._boundary_rows(form, geometry)
        elif info["geometry"]:
            kinds = ("faces", "edges") if "holes" in info["geometry"] else info["geometry"]
            empty = {
                "holes": tr("Select holes"),
                "faces": tr("Select faces"),
                "edges": tr("Select edges"),
            }[info["geometry"][0]]
            if info.get("bosses"):
                empty = tr("Select holes or bosses")
            if info.get("curves"):
                # ("Select faces or sketch curves" was cut off: the box has room for about 25)
                empty = {
                    "holes": tr("Holes or sketch curves"),
                    "faces": tr("Faces or sketch curves"),
                    "edges": tr("Edges or sketch curves"),
                }[info["geometry"][0]]
            box = self.selection_box(GEOMETRY, "geometry", empty, kinds=kinds)
            form.addRow(info["what"], box.widget)
        if self.kind == "face":
            note = QtWidgets.QLabel(tr("Nothing picked: the whole top of the stock is faced."))
            note.setWordWrap(True)
            form.addRow(note)
        if self.kind in core.REST_KINDS:
            self._rest_rows(form, geometry)
        if "holes" in info["geometry"]:
            form.addRow(
                self.tick(
                    "same_diameter",
                    tr("Select Same Diameter"),
                    geometry["same_diameter"],
                    tr("Every hole of the same diameter as a picked one is machined too"),
                )
            )
        if self.kind in ("contour2d", "chamfer2d"):
            tick = self.tick(
                "flip_side",
                tr("Machine the Other Side"),
                geometry["flip_side"],
                (
                    tr("Cut on the other side of the picked contours")
                    if self.kind == "contour2d"
                    else tr("Cut on the other side of the picked sketch curves")
                ),
            )
            form.addRow(tick)
            self.rows["flip_side"] = (None, tick)
        if self.kind == "contour2d":
            tabs = geometry["tabs"]
            form.addRow(
                self.tick(
                    "tabs_on",
                    tr("Tabs"),
                    tabs["on"],
                    tr("Leave small bridges that hold the part in the stock"),
                )
            )
            self._row(
                form,
                "tabs_shape",
                tr("Tab Shape"),
                self.choice("tabs_shape", [(t, k) for k, t in core.TAB_SHAPES], tabs["shape"]),
            )
            self._row(
                form, "tabs_width", tr("Tab Width", about="a small bridge that holds the part while it is milled"), self.number("tabs_width", tabs["width"]).widget
            )
            self._row(
                form,
                "tabs_height",
                tr("Tab Height"),
                self.number("tabs_height", tabs["height"]).widget,
            )
            self._row(
                form,
                "tabs_positioning",
                tr("Tab Positioning"),
                self.choice(
                    "tabs_positioning",
                    [(t, k) for k, t in core.TAB_POSITIONING],
                    tabs["positioning"],
                ),
            )
            self._row(
                form,
                "tabs_distance",
                tr("Tab Distance"),
                self.number("tabs_distance", tabs["distance"]).widget,
            )
            self._row(
                form,
                "tabs_count",
                tr("Tabs per Contour"),
                self.plain_number("tabs_count", int(tabs["count"]), 1, 100),
            )
            # Fusion's Tab Positioning "At points": each click on the contour is a tab
            self.tab_points = [list(point) for point in tabs.get("points") or []]
            points = self.selection_box(
                TABS, "tabs_points", tr("Click on the contour"), kinds=("edges", "faces")
            )
            points.widget.setToolTip(
                tr("Click on the picked contour where each tab goes; the X takes them all away")
            )
            self._row(form, "tabs_points", tr("Tab Positions"), points.widget)
            self._tabs_text()

    def _boundary_rows(self, form, geometry):
        """Fusion's Machining Boundary: where a 3D strategy may cut."""
        self._row(
            form,
            "boundary",
            tr("Machining Boundary"),
            self.choice(
                "boundary",
                [(t, k) for k, t in core.BOUNDARIES],
                geometry["boundary"],
                tr(
                    "Where this operation cuts. None: everywhere in the stock. Silhouette: inside the "
                    "part's outline seen from above. Selection: inside the faces, edges or sketch "
                    "curves you click"
                ),
            ),
        )
        box = self.selection_box(
            GEOMETRY, "geometry", tr("Faces, edges or sketches"), kinds=("faces", "edges")
        )
        self._row(form, "geometry", tr("Boundary Selection"), box.widget)
        self._row(
            form,
            "containment",
            tr("Tool Containment"),
            self.choice(
                "containment",
                [(t, k) for k, t in core.CONTAINMENTS],
                geometry["containment"],
                tr(
                    "How far the tool goes at the boundary: all of it stays inside, its middle goes up "
                    "to the boundary, or it goes just past it"
                ),
            ),
        )
        self._row(
            form,
            "boundary_offset",
            tr("Additional Offset"),
            self.number(
                "boundary_offset",
                geometry["boundary_offset"],
                tr(
                    "How much further out the tool goes (with Tool Inside: how much further in it stays)"
                ),
            ).widget,
        )

    def _rest_rows(self, form, geometry):
        """Fusion's Rest Machining: only what was left before."""
        form.addRow(
            self.tick(
                "rest",
                tr("Rest Machining"),
                geometry["rest"],
                tr(
                    "Only what a bigger tool before this one left: the corners and the narrow "
                    "places it did not get into"
                ),
            )
        )
        diameter, corner = geometry["rest_diameter"], geometry["rest_corner"]
        if not geometry["rest"]:
            diameter, corner = self._tool_before()
        solid = self.kind not in ("pocket2d", "adaptive2d")
        if solid:
            self._row(
                form,
                "rest_source",
                tr("Source"),
                self.choice(
                    "rest_source",
                    [(t, k) for k, t in core.REST_SOURCES],
                    geometry["rest_source"],
                    tr(
                        "From Tool: what a tool of this size cannot reach. From Operations Before: what "
                        "the operations before this one in the setup really leave"
                    ),
                ),
            )
        self._row(
            form,
            "rest_diameter",
            tr("Tool Diameter"),
            self.number(
                "rest_diameter", diameter, tr("The diameter of the tool that cut there before")
            ).widget,
        )
        if solid:
            self._row(
                form,
                "rest_corner",
                tr("Corner Radius"),
                self.number(
                    "rest_corner",
                    corner,
                    tr("That tool's corner radius (a ball end mill: half its " "diameter)"),
                ).widget,
            )

            self._row(
                form,
                "rest_ignore",
                tr("Ignore Less Than"),
                self.number(
                    "rest_ignore",
                    geometry["rest_ignore"],
                    tr(
                        "Thinner material than this is left where it is, like the ridges between the "
                        "passes of a ball end mill. 0: all of it is cut"
                    ),
                ).widget,
            )

    def _tool_before(self):
        """(diameter, corner radius) of the tool that cleared last in this setup (Rest
        Machining's start)."""
        found = float(self.options["geometry"]["rest_diameter"]), 0.0
        try:
            cam = _cam()
            for op in cam.operations(self.setup):
                if op is self.op:
                    break
                data = cam.op_data(op)
                tool = data["options"]["tool"] or {}
                if data["kind"] in core.REST_KINDS and tool.get("diameter"):
                    size = float(tool["diameter"])
                    corner = {"ball": size / 2.0, "bull": float(tool.get("corner_radius") or 0.0)}
                    found = size, corner.get(tool["type"], 0.0)
        except Exception as exc:
            log("manufacture: the tool before: %s" % exc)
        return found

    def _heights_tab(self):
        form = self._page(tr("Heights"))
        heights = self.options["heights"]
        for key in core.HEIGHT_KEYS:
            sources = list(core.HEIGHT_FROM[key])
            if "holes" in self.info_["geometry"]:
                sources = ["hole_top", "hole_bottom"] + sources
            spec = heights[key]
            line = QtWidgets.QWidget()
            row = QtWidgets.QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(_swatch(core.HEIGHT_COLORS[key]))
            row.addWidget(
                self.choice(
                    "from_" + key, [(core.FROM_TITLES[s], s) for s in sources], spec["from"]
                ),
                1,
            )
            form.addRow(core.HEIGHT_TITLES[key], line)
            z_label = QtWidgets.QLabel("")
            z_label.setObjectName(panels.PREFIX + "z_" + key)
            offset = QtWidgets.QWidget()
            offset_row = QtWidgets.QHBoxLayout(offset)
            offset_row.setContentsMargins(0, 0, 0, 0)
            offset_row.addWidget(self.number("offset_" + key, spec["offset"]).widget, 1)
            offset_row.addWidget(z_label)
            form.addRow(tr("Offset"), offset)
            self.z_labels[key] = z_label

    def _field(self, form, key, table, values):
        label, how, tip = table[key]
        value = values.get(key)
        if value is None:
            value = self._tool_default(key)
        if how == "tick":
            widget = self.tick(key, label, value, tip)
            form.addRow(widget)
            self.rows[key] = (None, widget)
            return
        if how == "mm":
            finer = int(key in ("tolerance", "cusp_height"))  # (0.0004 in)
            widget = self.number(key, value, tip, finer=finer).widget
        elif how == "deg":
            widget = self.plain_number(key, float(value), -360.0, 360.0, 2, 1.0, " deg", tip)
        elif how == "s":
            widget = self.plain_number(key, float(value), 0.0, 60.0, 2, 0.1, " s", tip)
        elif how == "int":
            widget = self.plain_number(key, int(value), 0, 20, tip=tip)
        else:
            rows = [
                (
                    r[1],
                    r[0],
                    r[2] if len(r) > 2 else True,
                    (
                        ""
                        if len(r) < 3 or r[2]
                        else tr("Not in Fission 180: FreeCAD's engine cannot do it")
                    ),
                )
                for r in how
                if not (key == "ramp" and r[0] == "helix" and self.kind in ("slot", "trace"))
            ]
            widget = self.choice(key, rows, value, tip)
        self._row(form, key, label, widget)

    def _row(self, form, key, label, widget):
        text = QtWidgets.QLabel(label)
        form.addRow(text, widget)
        self.rows[key] = (text, widget)

    def _passes_tab(self):
        form = self._page(tr("Passes"))
        for key in PASSES[self.kind]:
            self._field(form, key, PASS_FIELDS, self.options["passes"])

    def _linking_tab(self):
        form = self._page(tr("Linking"))
        keys = LINKING[self.kind]
        if not keys:
            note = QtWidgets.QLabel(tr("This operation links its passes by itself."))
            note.setWordWrap(True)
            form.addRow(note)
        for key in keys:
            self._field(form, key, LINK_FIELDS, self.options["linking"])
        if self.kind == "contour2d":
            # Fusion's Entry positions: a click on the contour is where it starts (and the
            # leads and the ramp are)
            self.entry_points = [list(p) for p in self.options["linking"].get("entry_points") or []]
            box = self.selection_box(
                ENTRY, "entry_points", tr("Click on the contour"), kinds=("edges", "faces")
            )
            box.widget.setToolTip(
                tr(
                    "Click on the picked contour where the tool comes onto it (one place a "
                    "contour); the X takes them all away. Without one, each pass starts in the "
                    "middle of its longest straight side"
                )
            )
            self._row(form, "entry_points", tr("Entry Positions"), box.widget)
            self._points_text(ENTRY)

    def _tool_default(self, key):
        """What a field left to the tool shows: the tool's own value."""
        tool = self._some_tool()
        d = tool["diameter"]
        cutting = tool["cutting"]
        return {
            "cusp_height": core.cusp_of(tool, self._over(tool)),
            "stepover": cutting.get("stepover") or 0.4 * d,
            "roughing_stepover": cutting.get("stepover") or 0.4 * d,
            "optimal_load": min(cutting.get("stepover") or 0.4 * d, 0.4 * d),
            "stepdown": cutting.get("stepdown") or 0.5 * d,
            "peck_depth": d,
            "pitch": cutting.get("stepdown") or 0.5 * d,
            "lead_radius": d if self._comp() == "control" else d / 2.0,
            "lead_linear": d if self._comp() in core.MACHINE_COMP else 0.0,
            "lead_sweep": 90.0,
            "helix_diameter": core.tidy(0.95 * d, design_units.length_unit(self.doc)),
        }.get(key, 0.0)

    # -- the tool ----------------------------------------------------------------------------
    def _some_tool(self):
        """The picked tool, or the one whose numbers are shown until there is one."""
        return self.tool or core.no_tool(design_units.length_unit(self.doc))

    def _feed(self, key, values):
        """A speed or feed for its box: whole rpm and mm/min; 24 in/min is 609.6 mm/min."""
        if key != "spindle_speed" and design_units.design_is_inch(self.doc):
            return float(values[key])
        return int(round(values[key]))

    def _tool_shown(self):
        tool = self.tool
        if not tool:
            self.tool_button.setText(tr("Select..."))
            self.tool_text.setText(
                tr("No tool yet: click Select to pick one from the Tool Library.")
            )
            return
        self.tool_button.setText(core.tool_title(tool))
        self.tool_text.setText(
            trn(
                "{type}, {n} flute, {material}; flute length {length}",
                "{type}, {n} flutes, {material}; flute length {length}",
                tool["flutes"],
                type=core.TOOL_TYPES[tool["type"]][0],
                material=known_text(tool["material"]),
                length=core.length_text(tool["flute_length"], tool.get("unit", "mm")),
            )
        )

    def _machine(self):
        return _cam().setup_options(self.setup)["machine"]

    def _pick_tool(self):
        try:
            from . import manufacture_tools_ui

            manufacture_tools_ui.open_library(
                self.doc,
                on_select=self.set_tool,
                kinds=self.info_["tools"],
                current=(self.tool or {}).get("id"),
            )
        except Exception as exc:
            warn("%s: tool library: %s" % (self.title, exc))

    def _preset_rows(self, tool):
        """The Preset list has the picked tool's own presets."""
        box = self.inputs["preset"]
        box.blockSignals(True)
        try:
            box.clear()
            for title, key in core.preset_choices(tool):
                box.addItem(title, key)
        finally:
            box.blockSignals(False)

    def save_preset(self, name=None):
        """Fusion's own presets from an operation: its speeds, feeds, stepdown and stepover kept
        with the tool, in the operation and in the library it is from (`name`: tests)."""
        try:
            if not self.tool:
                self.say(tr("Pick a tool first (Select...)."), error=True)
                return None
            if name is None:
                shown = str(self.value("preset"))
                old = shown[len(core.OWN_PRESET) :] if shown.startswith(core.OWN_PRESET) else ""
                name, ok = QtWidgets.QInputDialog.getText(
                    self.form,
                    tr("Save Preset"),
                    tr("Name of the preset (for example the material)"),
                    text=old,
                )
                if not ok:
                    return None
            cutting = dict(self.tool["cutting"], coolant=self.value("coolant"))
            for key, *_rest in FEED_FIELDS:
                cutting[key] = float(self.value("feed_" + key))
            for key in ("stepdown", "stepover"):
                if key in self.inputs:
                    cutting[key] = float(self.value(key))
            tool = core.add_preset(self.tool, name, cutting)
            from . import manufacture_tools

            kept = manufacture_tools.keep_presets(tool)
            self.set_tool(core.merge(tool, {"preset": core.OWN_PRESET + name.strip()}))
            self.say(
                (
                    tr(
                        "Preset {name} kept with the tool, in the library {library}.",
                        name=name.strip(),
                        library=manufacture_tools.library_title(kept),
                    )
                    if kept
                    else tr(
                        "Preset {name} kept with the tool, in the Document list of this design.",
                        name=name.strip(),
                    )
                )
            )
            return kept
        except core.CamError as exc:
            self.say(str(exc), error=True)
        except Exception as exc:
            warn("%s: preset: %s" % (self.title, exc))
        return None

    def set_tool(self, tool):
        """A tool was picked: its cutting data fills the feeds and the fields left to it."""
        try:
            if self._closed:
                return
            tool = core.tool(tool)
            # (a job is of one material: another tool keeps the preset that was chosen)
            key = tool.get("preset") or self.value("preset") or core.CUSTOM_PRESET
            if key.startswith(core.OWN_PRESET) and core.own_preset(tool, key) is None:
                key = core.CUSTOM_PRESET  # (another tool's own)
            self._preset_rows(tool)
            self.tool = core.with_preset(tool, key, self._machine())
            self.put("preset", key)
            LAST_TOOL[self.tool["type"]] = self.tool
            cutting = self.tool["cutting"]
            for key, _label, _suffix, _low, _high in FEED_FIELDS:
                self.put("feed_" + key, self._feed(key, cutting))
            self.put("coolant", cutting.get("coolant", "disabled"))
            for key in (
                "stepover",
                "cusp_height",
                "roughing_stepover",
                "optimal_load",
                "stepdown",
                "peck_depth",
                "pitch",
                "lead_radius",
                "helix_diameter",
            ):
                if key in self.inputs:
                    self.put(key, self._tool_default(key))
            if "v_carve" in self.inputs and not self.editing:
                self.put("v_carve", self.tool["type"] == "chamfer")
            self._show_rows()  # (Cusp Height: for a round tool only)
            self._tool_shown()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    # -- rows and picks ----------------------------------------------------------------------
    def _show_rows(self):
        for key, need in NEEDS.items():
            if key in self.rows and need in self.inputs:
                on = bool(self.value(need))
                label, widget = self.rows[key]
                if label is not None:
                    label.setVisible(on)
                widget.setVisible(on)
        if self.kind == "chamfer2d" and "flip_side" in self.rows:
            # (the part's own edges have one side a chamfer can be on)
            drawn = any(
                manufacture_curves.is_curves(obj) for obj, _s in self.box_picks.get(GEOMETRY) or []
            )
            self.rows["flip_side"][1].setVisible(drawn)
        if "finishing_stepover" in self.rows:
            final = bool(self.value("multiple_depths") and self.value("finish_final"))
            some = bool(self.value("finishing_passes"))
            for key, on in (
                ("finishing_stepover", some or (final and self.kind == "contour2d")),
                ("repeat_finish", some or self.kind == "contour2d"),
            ):
                label, widget = self.rows[key]
                if label is not None:
                    label.setVisible(on)
                widget.setVisible(on)
        for key, on in (
            ("cusp_height", self.kind == "scallop" and core.corner_of(self._some_tool())),
            ("stepover", self.kind != "pencil" or bool(self.value("pencil_stepovers"))),
            ("direction", self.kind != "radial" or not self.value("both_ways")),
        ):
            for widget in self.rows.get(key, ()):
                widget.setVisible(bool(on))
        if "rest" in self.inputs:
            on = bool(self.value("rest"))
            from_tool = "rest_source" not in self.inputs or self.value("rest_source") == "tool"
            for key, show in (
                ("rest_source", on),
                ("rest_diameter", on and from_tool),
                ("rest_corner", on and from_tool),
                ("rest_ignore", on and not from_tool),
            ):
                for widget in self.rows.get(key, ()):
                    widget.setVisible(show)
        if "boundary" in self.inputs:
            how = self.value("boundary")
            for key, show in (
                ("geometry", how == "selection"),
                ("containment", how != "none"),
                ("boundary_offset", how != "none"),
            ):
                for widget in self.rows[key]:
                    widget.setVisible(show)
        if self.kind == "contour2d":
            on = bool(self.value("tabs_on"))
            by_distance = self.value("tabs_positioning") == "distance"
            by_count = self.value("tabs_positioning") == "count"
            at_points = self.value("tabs_positioning") == "points"
            for key in (
                "tabs_shape",
                "tabs_width",
                "tabs_height",
                "tabs_positioning",
                "tabs_distance",
                "tabs_count",
                "tabs_points",
            ):
                show = (
                    on
                    and (key != "tabs_distance" or by_distance)
                    and (key != "tabs_count" or by_count)
                    and (key != "tabs_points" or at_points)
                )
                label, widget = self.rows[key]
                label.setVisible(show)
                widget.setVisible(show)
            if not (on and at_points) and self.active_box == TABS:
                self.activate(GEOMETRY)  # (its box went: the contour's takes the clicks)
        if self.kind == "thread":
            custom = self.value("thread") == thread_mill.CUSTOM
            several = (self.value("thread_passes") or 1) > 1
            for key, show in (
                ("thread_pitch", custom),
                ("pitch_diameter_offset", custom),
                ("thread_stepover", several),
            ):
                label, widget = self.rows[key]
                label.setVisible(show)
                widget.setVisible(show)
        if self.kind == "drill":
            cycle = self.value("cycle")
            for key, show in (
                ("peck_depth", cycle in ("chip_breaking", "deep_drilling")),
                ("dwell", cycle == "counterboring"),
            ):
                label, widget = self.rows[key]
                label.setVisible(show)
                widget.setVisible(show)
        for key, show in (
            ("lead_radius", "lead_in"),
            ("lead_sweep", "lead_in"),
            ("lead_linear", "lead_in"),
            ("ramp_angle", "ramp"),
        ):
            if key in self.rows and show in self.inputs:
                value = self.value(show)
                on = bool(value) if show == "lead_in" else value != "plunge"
                if show == "lead_in" and "lead_out" in self.inputs:
                    on = on or bool(self.value("lead_out"))
                label, widget = self.rows[key]
                label.setVisible(on)
                widget.setVisible(on)
        self._show_unused()

    # Tolerance, Lead-In Feedrate and Ramp Feedrate: the field's key in the dialog
    USED_FIELDS = (
        ("tolerance", "tolerance"),
        ("leadin_feed", "feed_leadin_feed"),
        ("ramp_feed", "feed_ramp_feed"),
    )

    def _show_unused(self):
        """A field this operation's toolpath does not use is greyed, and its tip says why
        (a typed value that did nothing was a silent failure): manufacture_core.unused_fields
        knows which, as the fields stand now (Ramp Type Plunge, Lead-In off, tabs on...)."""
        try:
            unused = core.unused_fields(self.kind, self.read())
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return
        if not hasattr(self, "_tips"):
            self._tips = {}
        for field, key in self.USED_FIELDS:
            box = self.inputs.get(key)
            if box is None:
                continue
            widget = getattr(box, "widget", box)
            if key not in self._tips:
                self._tips[key] = widget.toolTip()
            reason = unused.get(field)
            widget.setEnabled(reason is None)
            widget.setToolTip(reason or self._tips[key])
            row = self.rows.get(key)
            if row is not None and row[0] is not None:
                row[0].setEnabled(reason is None)
                row[0].setToolTip(reason or "")

    def unused_reason(self, field):
        """Why a field is greyed ("" when it is used): for tests."""
        key = dict(self.USED_FIELDS)[field]
        box = self.inputs.get(key)
        if box is None:
            return None
        widget = getattr(box, "widget", box)
        return "" if widget.isEnabled() else widget.toolTip()

    def _over(self, tool):
        """The Stepover that is set (None in the options: the tool's own)."""
        if "stepover" in self.inputs:
            return float(self.value("stepover"))
        return float(
            self.options["passes"].get("stepover")
            or tool["cutting"].get("stepover")
            or 0.4 * tool["diameter"]
        )

    def _cusps(self, key):
        """Scallop's Stepover and Cusp Height: change one and the other follows."""
        if "cusp_height" not in self.inputs or key not in ("stepover", "cusp_height"):
            return
        tool = self._some_tool()
        if core.corner_of(tool) <= 0:
            return
        if key == "stepover":
            self.put("cusp_height", core.cusp_of(tool, self.value("stepover")))
            return
        try:
            self.put("stepover", core.stepover_of_cusp(tool, self.value("cusp_height")))
        except core.CamError:
            pass  # (the "0" of a "0.05" being typed; apply() says it if it stays)

    def _comp(self):
        if "compensation" in getattr(self, "inputs", {}):
            return self.value("compensation")
        return self.options["passes"].get("compensation")

    def fields_changed(self, key):
        if key == "compensation":
            self._comp_leads()
        self._cusps(key)
        if key == "preset" and self.tool:
            self.set_tool(core.merge(self.tool, {"preset": self.value("preset")}))
        self._show_rows()

    def _comp_leads(self):
        """Compensation in the control needs both leads, a straight lead at least the tool's
        radius long and (In control) a lead arc wider than the tool: picking it puts the
        leads' fields where it works, as Fusion's defaults do."""
        try:
            comp = self.value("compensation")
            if comp not in core.MACHINE_COMP:
                return
            d = float(self._some_tool()["diameter"])
            for key in ("lead_in", "lead_out"):
                if key in self.inputs and not self.value(key):
                    self.put(key, True)
            if "lead_linear" in self.inputs and float(self.value("lead_linear") or 0) < d / 2.0:
                self.put("lead_linear", d)
            if (
                comp == "control"
                and "lead_radius" in self.inputs
                and float(self.value("lead_radius") or 0) <= d / 2.0
            ):
                self.put("lead_radius", d)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _tab_changed(self, index):
        try:  # the Geometry tab's box takes the clicks while that tab shows
            if GEOMETRY in self.boxes and self.active_box not in POINTS:
                self.activate(GEOMETRY if index == 1 else self.active_box)
            self.schedule()  # (the planes come and go with the Heights tab)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def allow(self, obj, short):
        """Sketch curves and texts too, where Fusion takes them (manufacture_curves)."""
        if self.info_.get("curves") and self.active_box is not None and short:
            if manufacture_curves.is_sketch(obj):
                return short.startswith(("Edge", "InternalFace"))
            if manufacture_curves.is_curves(obj):
                return short.startswith(("Edge", "Face"))
        return super().allow(obj, short)

    def _pick_of(self, index, obj, short):
        if manufacture_curves.is_sketch(obj):
            return obj, short
        if manufacture_curves.is_curves(obj):
            return obj, ""  # (a click on a letter takes the text)
        return super()._pick_of(index, obj, short)

    def _lettered(self, entry):
        """A click on the part right on a letter of a shown text that lies there is a click on
        the text: letter and face are at one height, and FreeCAD finds the face."""
        obj, short, point = entry
        if (
            point is None
            or not self.info_.get("curves")
            or not short.startswith("Face")
            or manufacture_curves.is_curves(obj)
        ):
            return entry
        found = manufacture_curves.text_at(self.doc, point)
        return (found, "Face1", point) if found is not None else entry

    def shown(self):
        found = super().shown()
        if self.active_box != GEOMETRY:
            return found
        out = []
        for obj, names in found:
            if not names and manufacture_curves.is_curves(obj):
                names = ["Face%d" % (i + 1) for i in range(len(obj.Shape.Faces))]
            out.append((obj, names))
        return out

    def pick_allowed(self, index, obj, short, body):
        if "holes" not in self.info_["geometry"]:
            return True
        try:
            element = obj.Shape.getElement(short)
            if short.startswith("Face"):
                return element.Surface.TypeId == "Part::GeomCylinder"
            return element.Curve.TypeId == "Part::GeomCircle"
        except Exception:
            return False

    # -- tabs at points ----------------------------------------------------------------------
    def _tabs_text(self):
        self._points_text(TABS)

    def _points(self, index):
        return getattr(
            self, {TABS: "tab_points", ENTRY: "entry_points", CENTER: "center_points"}[index]
        )

    def _points_text(self, index):
        box = self.boxes.get(index)
        if box is not None:
            count = len(self._points(index))
            if count and index == CENTER:  # (where it is in the design)
                texts = [design_units.length_text(c) for c in self.center_points[0]]
                texts[:-1] = [text.split(" ")[0] for text in texts[:-1]]  # ("22, 20, 16 mm")
                box.set_text(", ".join(texts))
                return
            box.set_text(trn("{n} point", "{n} points", count) if count else None)

    def box_text(self, index):
        if index == GEOMETRY and self.kind == "chamfer2d" and "flip_side" in self.rows:
            self._show_rows()
        if index in POINTS:
            self._points_text(index)
            return
        super().box_text(index)
        picks = self.box_picks.get(index) or []
        texts = [obj for obj, sub in picks if not sub]
        if texts:  # ("1 body" for a whole text)
            curves = len([1 for _obj, sub in picks if sub])
            words = [trn("{n} text", "{n} texts", len(texts))]
            if curves:
                words.append(trn("{n} more", "{n} more", curves))
            self.boxes[index].set_text(tjoin(", ", words))

    def clear_field(self, index):
        if index in POINTS:
            try:
                del self._points(index)[:]
                self._points_text(index)
                self._sync()
                self.schedule()
            except Exception as exc:
                warn("%s: %s" % (self.title, exc))
            return
        super().clear_field(index)

    def picks_changed(self, added, dropped):
        """While Tab Positions (or Entry Positions) takes the clicks, a click on the model is
        a tab's place (an entry's, a center's: the point clicked, in design coordinates), not a
        face or edge to machine."""
        if self.active_box not in POINTS:
            return super().picks_changed([self._lettered(e) for e in added], dropped)
        points = self._points(self.active_box)
        if self.active_box == TABS:
            size = float(self.value("tabs_width"))
        else:
            size = float(self._some_tool()["diameter"])
        changed = False
        for obj, short, point in added:
            if point is None or not short or not self.allow(obj, short):
                continue
            if self.active_box == CENTER:
                point = _round_center(obj, short) or point
                points[:] = [[round(float(c), 4) for c in point]]
                changed = True
                continue
            xyz = [round(float(c), 4) for c in point]
            near = [p for p in points if sum((a - b) ** 2 for a, b in zip(p, xyz)) < size**2]
            if near:  # (a click on one takes it away again)
                for p in near:
                    points.remove(p)
            else:
                points.append(xyz)
            changed = True
        if changed or added:
            try:  # (the same edge is clicked again for the next tab)
                Gui.Selection.clearSelection()
            except Exception:
                pass
        if changed:
            self._points_text(self.active_box)
        return changed

    def _tab_marks(self, frame):
        """A cross on each tab position (in the setup's coordinates), while the dialog shows."""
        from . import manufacture_view

        marks = []
        if (
            self.kind == "contour2d"
            and self.value("tabs_on")
            and (self.value("tabs_positioning") == "points")
        ):
            inverse = frame.placement.inverse()
            size = max(1.0, float(self.value("tabs_width")) / 2.0)
            for point in self.tab_points:
                c = inverse.multVec(App.Vector(*point))
                marks.append([(c.x - size, c.y, c.z), (c.x + size, c.y, c.z)])
                marks.append([(c.x, c.y - size, c.z), (c.x, c.y + size, c.z)])
                marks.append([(c.x, c.y, c.z - size), (c.x, c.y, c.z + size)])
        if self.kind == "contour2d" and getattr(self, "entry_points", None):
            inverse = frame.placement.inverse()
            size = max(1.0, float(self._some_tool()["diameter"]) / 2.0)
            for point in self.entry_points:  # (an entry: a cross with a short upright)
                c = inverse.multVec(App.Vector(*point))
                marks.append([(c.x - size, c.y - size, c.z), (c.x + size, c.y + size, c.z)])
                marks.append([(c.x - size, c.y + size, c.z), (c.x + size, c.y - size, c.z)])
                marks.append([(c.x, c.y, c.z), (c.x, c.y, c.z + 2.0 * size)])
        for point in getattr(self, "center_points", ()):
            c = frame.placement.inverse().multVec(App.Vector(*point))
            size = max(1.0, float(self._some_tool()["diameter"]))
            marks.append([(c.x - size, c.y, c.z), (c.x + size, c.y, c.z)])
            marks.append([(c.x, c.y - size, c.z), (c.x, c.y + size, c.z)])
            marks.append([(c.x, c.y, c.z), (c.x, c.y, c.z + 2.0 * size)])
        manufacture_view.show_marks(self.doc, frame, marks)

    def expand_pick(self, index, pick):
        """Chain selection: a picked edge stands for the whole loop at its height."""
        body, sub = pick
        if manufacture_curves.is_sketch(body):
            try:
                if sub.startswith("InternalFace"):
                    return [(body, n) for n in manufacture_curves.around(body, sub)] or [pick]
                if self.kind == "slot":
                    return [pick]
                return [(body, name) for name in manufacture_curves.chain(body, sub)]
            except Exception as exc:
                warn("%s: chain selection: %s" % (self.title, exc))
                return [pick]
        if (
            not sub.startswith("Edge")
            or self.kind
            not in (
                "contour2d",
                "pocket2d",
                "adaptive2d",
                "chamfer2d",
            )
            + core.BOUNDARY_KINDS
        ):
            return [pick]
        try:
            cam = _cam()
            frame = cam.frame(self.setup)
            i = frame.index_of(body)
            if i is None:
                return [pick]
            return [(body, name) for name in cam.chain(frame.shapes[i], sub)]
        except Exception as exc:
            warn("%s: chain selection: %s" % (self.title, exc))
            return [pick]

    # -- reading the fields ----------------------------------------------------------------
    def read(self):
        options = core.merge(self.options, None)
        options["tool"] = self.tool
        options["coolant"] = self.value("coolant")
        options["feeds"] = {key: float(self.value("feed_" + key)) for key, *_rest in FEED_FIELDS}
        for key in PASSES[self.kind]:
            options["passes"][key] = self.value(key)
        for key in LINKING[self.kind]:
            options["linking"][key] = self.value(key)
        if self.kind == "contour2d":
            options["linking"]["entry_points"] = [list(p) for p in self.entry_points]
        for key in core.HEIGHT_KEYS:
            options["heights"][key] = {
                "from": self.value("from_" + key),
                "offset": self.value("offset_" + key),
            }
        options["passes"]["cusp_height"] = None  # (the Stepover says it)
        geometry = options["geometry"]
        if self.kind in core.CENTER_KINDS:
            geometry["center"] = [list(p) for p in self.center_points]
        if "same_diameter" in self.inputs:
            geometry["same_diameter"] = bool(self.value("same_diameter"))
        if "rest" in self.inputs:
            geometry["rest"] = bool(self.value("rest"))
            geometry["rest_diameter"] = float(self.value("rest_diameter"))
        if "rest_source" in self.inputs:
            geometry["rest_source"] = self.value("rest_source")
            geometry["rest_corner"] = float(self.value("rest_corner"))
            geometry["rest_ignore"] = float(self.value("rest_ignore"))
        if "boundary" in self.inputs:
            for key in ("boundary", "containment"):
                geometry[key] = self.value(key)
            geometry["boundary_offset"] = float(self.value("boundary_offset"))
        if "flip_side" in self.inputs:
            geometry["flip_side"] = bool(self.value("flip_side"))
        if self.kind == "contour2d":
            geometry["tabs"] = {
                "on": bool(self.value("tabs_on")),
                "shape": self.value("tabs_shape"),
                "width": self.value("tabs_width"),
                "height": self.value("tabs_height"),
                "positioning": self.value("tabs_positioning"),
                "distance": self.value("tabs_distance"),
                "count": int(self.value("tabs_count")),
                "points": [list(point) for point in self.tab_points],
            }
        return options

    def apply(self):
        """Put the fields and picks into the operation; returns (problem or None, plan)."""
        cam = _cam()
        try:
            if self.kind == "scallop" and core.corner_of(self._some_tool()) > 0:
                core.stepover_of_cusp(self._some_tool(), self.value("cusp_height"))  # (says why)
            options = core.op_options(self.kind, self.read())
            cam.update_operation(
                self.op, refs=list(self.box_picks.get(GEOMETRY) or []), options=options
            )
            return None, cam.plan(self.op)
        except core.CamError as exc:
            return str(exc), None

    def _preview(self):
        if not bodies.alive(self.op) or not bodies.alive(self.setup):
            return
        from . import manufacture_view

        cam = _cam()
        problem, planned = self.apply()
        heights = None
        try:
            frame = cam.frame(self.setup)
            heights = planned["heights"] if planned else cam.op_heights(self.op, frame)
        except core.CamError as exc:
            frame = None
            problem = problem or str(exc)
        except Exception as exc:
            frame = None
            warn("%s: %s" % (self.title, exc))
        for key, label in self.z_labels.items():
            label.setText(tr("Z {height} mm", height=core.fmt(heights[key], 3)) if heights else "")
            inside = key in (planned or {}).get("inside", ())
            label.setStyleSheet("color: #ff8a80;" if inside else "")  # (inside the stock)
        # (as in Fusion the planes show with their tab: they lie over what is to be picked)
        if frame is not None and heights and self.tabs.currentIndex() == HEIGHTS_TAB:
            manufacture_view.show_heights(self.doc, frame, heights)
        else:
            manufacture_view.drop("heights")
        if frame is not None and self.kind == "contour2d":
            self._tab_marks(frame)
        tool = self.tool
        if tool:
            speed = float(self.value("feed_spindle_speed"))
            feed = float(self.value("feed_cutting_feed"))
            surface, unit = 3.14159265 * tool["diameter"] * speed / 1000.0, "m/min"
            if design_units.design_is_inch(self.doc):
                surface, unit = surface / 0.3048, "ft/min"
            tooth = feed / max(speed * max(tool["flutes"], 1), 1.0)
            self.derived.setText(
                tr(
                    "Surface speed {speed} {unit}, feed per tooth {feed} mm",
                    speed=core.fmt(surface, 0),
                    unit=unit,
                    feed=core.fmt(tooth, 4 if unit == "ft/min" else 3),
                )
            )
        if problem:
            self.say(problem, error=False)
        elif planned and planned["warnings"]:
            self.say(tjoin(" ", planned["notes"] + planned["warnings"]), error=True)
        else:
            self.say(tjoin(" ", (planned or {}).get("notes") or []))

    # -- OK / Cancel -------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        self.flush_picks()
        if not bodies.alive(self.op) or not bodies.alive(self.setup):
            self.say(tr("The operation is gone (undone or deleted)."), error=True)
            return False
        problem, _planned = self.apply()
        if problem:
            self.say(problem, error=True)
            return False
        self.made = self.op
        label = self.op.Label
        self.finish_ok()
        log("%s %s" % ("edited" if self.editing else "added", label))
        ui = _ui()
        ui.STATE["active"][self.doc.Name] = self.setup.Name
        ui.show_ops(self.doc, [self.made.Name])
        ui.generate([self.made])
        from . import manufacture_browser

        manufacture_browser.select_row(self.doc, self.made)
        return True

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done

    def cleanup(self):
        try:
            from . import manufacture_tools_ui

            manufacture_tools_ui.close()
        except Exception:
            pass
        super().cleanup()


def _default_tool(doc, info):
    """The tool a new operation starts with: the one picked last that it can use, else the
    one the design's last operation of that kind of tool used."""
    for kind in info["tools"]:
        if kind in LAST_TOOL:
            return LAST_TOOL[kind]
    try:
        cam = _cam()
        for setup in reversed(cam.setups(doc)):
            for op in reversed(cam.operations(setup)):
                tool = cam.op_data(op)["options"].get("tool")
                if tool and tool["type"] in info["tools"]:
                    return tool
    except Exception:
        pass
    return None


def open_operation(doc, kind, setup=None):
    """A new operation of `kind` in the active setup (made first when there is none)."""
    if not commands.finish_open_dialog():
        return None
    cam = _cam()
    setup = setup or _ui().active_setup(doc)
    if setup is None and not cam.design_bodies(doc):
        commands.tell(tr("There is no solid body to machine yet: model the part in Design first."))
        return None
    if setup is not None and getattr(setup, "Suppressed", False):
        commands.tell(
            tr(
                "{setup} is suppressed: unsuppress it first (right-click in the browser).",
                setup=setup.Label,
            )
        )
        return None
    return _open(doc, setup, kind, None)


def edit_operation(op):
    """Edit an operation (browser: double-click or Edit)."""
    if not commands.finish_open_dialog():
        return None
    cam = _cam()
    setup = cam.setup_of(op)
    if setup is None:
        commands.tell(tr("That operation has no setup any more."))
        return None
    return _open(op.Document, setup, cam.op_data(op)["kind"], op)


def _open(doc, setup, kind, op):
    try:
        panel = OpPanel(doc, setup, kind, op)
    except core.CamError as exc:
        _drop_step(doc)
        commands.tell(str(exc))
        return None
    except Exception as exc:
        _drop_step(doc)
        warn("%s: %s" % (core.OPERATIONS[kind]["title"], exc))
        return None
    return panels.open_panel(panel)


def _drop_step(doc):
    from . import manufacture_setup_ui

    manufacture_setup_ui._drop_step(doc)
    QtCore.QTimer.singleShot(0, _ui().refresh)


COMMANDS = {}
