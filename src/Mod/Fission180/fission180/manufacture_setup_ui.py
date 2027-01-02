# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Setup dialog (MANUFACTURE > SETUP > New Setup, and Edit of a setup), with its three
tabs:

- **Setup**: the operation type (Milling), the Model (the bodies to machine; none picked =
  every solid body), the Work Coordinate System: Orientation (the model's own, or picked: Z
  axis / plane and X axis, Z and Y, X and Y, each with Flip) and Origin (model origin, a
  point of the stock's box, a point of the model's box, a picked point). The points of the
  box are the white dots drawn on it: click one (or choose it in the three drop-downs).
- **Stock**: Relative size box (no additional stock / sides and top-bottom / every side on
  its own, round up to a step), Fixed size box (size and where the model sits in it), From
  solid (a body of the design).
- **Post Process**: the program's name or number, its comment, the work offset (G54...).

The stock (see-through) and the axes are drawn on the model while the dialog is open and
follow every change. OK keeps the setup in one undo step; Cancel leaves no trace.
"""

import FreeCAD as App

from . import bodies, commands, log, warn
from . import manufacture_core as core
from . import manufacture_panels as panels
from .compat import QtWidgets
from .i18n import tjoin, tr

MODEL, ZPICK, XPICK, POINT, SOLID = range(5)
AXIS_NAMES = (("x", "X"), ("y", "Y"), ("z", "Z"))
POINT_WORDS = {
    "x": ((-1, tr("Left (-X)")), (0, tr("Middle")), (1, tr("Right (+X)"))),
    "y": ((-1, tr("Front (-Y)")), (0, tr("Middle")), (1, tr("Back (+Y)"))),
    "z": ((-1, tr("Bottom (-Z)")), (0, tr("Middle")), (1, tr("Top (+Z)"))),
}
PICK_TITLES = {
    "z_x": (tr("Z Axis"), tr("X Axis")),
    "z_y": (tr("Z Axis"), tr("Y Axis")),
    "x_y": (tr("X Axis"), tr("Y Axis")),
}


def _cam():
    from . import manufacture

    return manufacture


def _ui():
    from . import manufacture_ui

    return manufacture_ui


class SetupPanel(panels.CamPanel):
    title = tr("Setup")
    icon = "cam_setup"
    last = None

    def __init__(self, doc, setup=None):
        self.editing = setup is not None
        super().__init__(
            doc, (tr("Edit {setup}", setup=setup.Label)) if setup is not None else tr("New Setup")
        )
        SetupPanel.last = self
        cam = _cam()
        self.editing = setup is not None
        self.setup = setup if setup is not None else cam.create_setup(doc)
        self.made = None
        self.dots = None
        self.dots_key = None
        opts = cam.setup_options(self.setup)
        self.opts = opts
        self.form.setObjectName("Fission180CamSetupPanel")
        self.box_picks[MODEL] = [(b, "") for b in (self.setup.CamModels or [])]
        self.box_picks[ZPICK] = cam.picks(self.setup.CamZ)
        self.box_picks[XPICK] = cam.picks(self.setup.CamX)
        self.box_picks[POINT] = cam.picks(self.setup.CamPoint)
        solid = self.setup.CamStockSolid
        self.box_picks[SOLID] = [(solid, "")] if solid is not None else []
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("Fission180CamSetupTabs")
        self.layout.addRow(self.tabs)
        self._setup_tab(opts)
        self._stock_tab(opts)
        self._post_tab(opts)
        self.info = QtWidgets.QLabel("")
        self.info.setObjectName("Fission180CamSetupInfo")
        self.info.setWordWrap(True)
        self.layout.addRow(self.info)
        self.finish_layout()
        self.start_picking()
        for index in self.boxes:
            self.box_text(index)
        self._show_rows()
        self.activate(None)
        self.schedule()

    # -- the tabs --------------------------------------------------------------------------
    def _page(self, title):
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, title)
        return form

    def _setup_tab(self, opts):
        form = self._page(tr("Setup"))
        wcs = opts["wcs"]
        machine = opts["machine"]
        form.addRow(
            tr("Machine"),
            self.choice(
                "machine",
                [(row[1], row[0]) for row in core.MACHINES],
                machine["kind"],
                tr(
                    "The machine this setup runs on: the speeds of the tools you pick stay in its "
                    "reach, and an operation that asks for more says so"
                ),
            ),
        )
        self.machine_rows = []
        for key, title, suffix, tip in (
            ("min_spindle", tr("Slowest Spindle Speed"), " rpm", tr("0: no limit")),
            ("max_spindle", tr("Fastest Spindle Speed"), " rpm", tr("0: no limit")),
            (
                "max_feed",
                tr("Fastest Feedrate"),
                " mm/min",
                tr("The fastest it moves while cutting; 0: no limit"),
            ),
        ):
            label = QtWidgets.QLabel(title)
            field = self.plain_number(
                key, int(machine[key]), 0, 200000, step=100, suffix=suffix, tip=tip
            )
            form.addRow(label, field)
            self.machine_rows.append((label, field))
        form.addRow(
            tr("Operation Type"),
            self.choice(
                "operation_type", [(t, k, b, w) for k, t, b, w in core.OPERATION_TYPES], "milling"
            ),
        )
        form.addRow(
            tr("Model"),
            self.selection_box(MODEL, "model", tr("All bodies"), whole=True).widget,
        )
        form.addRow(QtWidgets.QLabel(tr("Work Coordinate System (WCS)")))
        form.addRow(
            tr("Orientation"),
            self.choice("orientation", [(t, k) for k, t in core.ORIENTATIONS], wcs["orientation"]),
        )
        self.z_label = QtWidgets.QLabel(tr("Z Axis"))
        self.x_label = QtWidgets.QLabel(tr("X Axis"))
        z_box = self.selection_box(ZPICK, "z_pick", tr("Select"), single=True)
        x_box = self.selection_box(XPICK, "x_pick", tr("Select"), single=True)
        form.addRow(self.z_label, z_box.widget)
        self.flip_z = self.tick("flip_z", tr("Flip Z Axis"), wcs["flip_z"])
        form.addRow(self.flip_z)
        form.addRow(self.x_label, x_box.widget)
        self.flip_x = self.tick("flip_x", tr("Flip X Axis"), wcs["flip_x"])
        form.addRow(self.flip_x)
        form.addRow(
            tr("Origin"), self.choice("origin", [(t, k) for k, t in core.ORIGINS], wcs["origin"])
        )
        self.point_rows = []
        for i, (axis, name) in enumerate(AXIS_NAMES):
            box = self.choice(
                "box_point_" + axis,
                [(text, value) for value, text in POINT_WORDS[axis]],
                wcs["box_point"][i],
                tr("Or click one of the white dots on the box"),
            )
            label = QtWidgets.QLabel(tr("Box Point {axis}", axis=name))
            form.addRow(label, box)
            self.point_rows.append((label, box))
        self.point_label = QtWidgets.QLabel(tr("Origin Point"))
        point_box = self.selection_box(
            POINT,
            "origin_point",
            tr("Select a point"),
            single=True,
            kinds=("faces", "edges", "vertices"),
        )
        form.addRow(self.point_label, point_box.widget)

    def _stock_tab(self, opts):
        form = self._page(tr("Stock"))
        stock = opts["stock"]
        form.addRow(
            tr("Mode"),
            self.choice("mode", [(t, k, b, w) for k, t, b, w in core.STOCK_MODES], stock["mode"]),
        )
        self.stock_rows = {}

        def row(group, label, widget):
            text = QtWidgets.QLabel(label) if label else None
            if text is None:
                form.addRow(widget)
            else:
                form.addRow(text, widget)
            self.stock_rows.setdefault(group, []).append((text, widget))

        row(
            "relative",
            tr("Stock Offset Mode"),
            self.choice(
                "offset_mode", [(t, k) for k, t in core.OFFSET_MODES], stock["offset_mode"]
            ),
        )
        row("sides", tr("Stock Side Offset"), self.number("side", stock["side"]).widget)
        row("sides", tr("Stock Top Offset"), self.number("top", stock["top"]).widget)
        row("sides", tr("Stock Bottom Offset"), self.number("bottom", stock["bottom"]).widget)
        for key, label in (
            ("xp", "+X"),
            ("xn", "-X"),
            ("yp", "+Y"),
            ("yn", "-Y"),
            ("zp", "+Z"),
            ("zn", "-Z"),
        ):
            row(
                "all",
                tr("Stock {side} Offset", side=label),
                self.number("all_" + key, stock["all"][key]).widget,
            )
        row(
            "relative",
            tr("Round Up to Nearest"),
            self.number("round_up", stock["round_up"], tr("0: no rounding")).widget,
        )
        row("fixed", tr("Width (X)"), self.number("width", stock["width"]).widget)
        row("fixed", tr("Depth (Y)"), self.number("depth", stock["depth"]).widget)
        row(
            "axis",
            tr("Axis"),
            self.choice("axis", [("Z", "z"), ("X", "x"), ("Y", "y")], stock.get("axis", "z")),
        )
        row(
            "round",
            tr("Diameter"),
            self.number(
                "diameter", stock["diameter"], tr("A round stock's axis is the setup's Z")
            ).widget,
        )
        row(
            "tube",
            tr("Inner Diameter"),
            self.number("inner_diameter", stock["inner_diameter"], tr("The tube's bore")).widget,
        )
        row("height", tr("Height (Z) / Length"), self.number("height", stock["height"]).widget)
        for axis, name in AXIS_NAMES:
            row(
                axis + "place",
                tr("Model Position {axis}", axis=name),
                self.choice(
                    axis + "_position",
                    [(t, k) for k, t in core.POSITIONS],
                    stock[axis + "_position"],
                ),
            )
            row(
                axis + "place",
                tr("Offset {axis}", axis=name),
                self.number(axis + "_offset", stock[axis + "_offset"]).widget,
            )
        solid = self.selection_box(
            SOLID, "stock_solid", tr("Select a body"), single=True, whole=True
        )
        row("solid", tr("Stock Solid"), solid.widget)
        note = QtWidgets.QLabel(
            tr(
                "What the setup before this one leaves of its stock, as it lies now (turn the "
                "part with the Setup tab's orientation): its simulation, never less material than "
                "there is. Until that setup's toolpaths are all generated and up to date, its "
                "whole stock is used."
            )
        )
        note.setWordWrap(True)
        note.setObjectName(panels.PREFIX + "preceding_note")
        row("preceding", "", note)

    def _post_tab(self, opts):
        form = self._page(tr("Post Process"))
        post = opts["post"]
        form.addRow(tr("Program Name/Number"), self.text("program", post["program"]))
        form.addRow(tr("Program Comment"), self.text("comment", post["comment"]))
        form.addRow(
            tr("WCS Offset"),
            self.plain_number(
                "wcs_offset", post["wcs_offset"], 1, 6, tip=tr("1 is G54, 2 is G55... 6 is G59")
            ),
        )

    def _show_rows(self):
        for label, field in self.machine_rows:
            label.setVisible(bool(self.value("machine")))
            field.setVisible(bool(self.value("machine")))
        orientation = self.value("orientation")
        picked = orientation != "model"
        titles = PICK_TITLES.get(orientation, (tr("Z Axis"), tr("X Axis")))
        self.z_label.setText(titles[0])
        self.x_label.setText(titles[1])
        for widget in (
            self.z_label,
            self.boxes[ZPICK].widget,
            self.x_label,
            self.boxes[XPICK].widget,
        ):
            widget.setVisible(picked)
        origin = self.value("origin")
        for label, box in self.point_rows:
            label.setVisible(origin in ("stock_point", "model_point"))
            box.setVisible(origin in ("stock_point", "model_point"))
        self.point_label.setVisible(origin == "selected")
        self.boxes[POINT].widget.setVisible(origin == "selected")
        mode = self.value("mode")
        offset_mode = self.value("offset_mode")
        axis = self.value("axis")
        show = {
            "relative": mode == "relative",
            "sides": (mode == "relative" and offset_mode == "sides_top_bottom")
            or mode == "rel_cylinder",
            "all": mode == "relative" and offset_mode == "all_sides",
            "fixed": mode == "fixed",
            "round": mode in ("fix_cylinder", "fix_tube"),
            "tube": mode == "fix_tube",
            "axis": mode in core.CYLINDER_MODES,
            "height": mode in ("fixed", "fix_cylinder", "fix_tube"),
            "xplace": mode == "fixed" or (mode in ("fix_cylinder", "fix_tube") and axis == "x"),
            "yplace": mode == "fixed" or (mode in ("fix_cylinder", "fix_tube") and axis == "y"),
            "zplace": mode == "fixed" or (mode in ("fix_cylinder", "fix_tube") and axis == "z"),
            "solid": mode == "solid",
            "preceding": mode == "preceding",
        }
        for group, rows in self.stock_rows.items():
            for label, widget in rows:
                if label is not None:
                    label.setVisible(show[group])
                widget.setVisible(show[group])

    def fields_changed(self, key):
        if key == "machine":
            usual = {row[0]: row[2:] for row in core.MACHINES}[self.value("machine")]
            for name, value in zip(core.MACHINE_KEYS, usual):
                self.put(name, int(value))
        self._show_rows()
        # the box a choice needs becomes the blue one (Fusion moves on to the next pick)
        if key == "orientation" and self.value("orientation") != "model":
            self.activate(ZPICK)
        elif key == "origin" and self.value("origin") == "selected":
            self.activate(POINT)
        elif key == "mode" and self.value("mode") == "solid":
            self.activate(SOLID)
        elif key in ("orientation", "origin", "mode") and self.active_box in (
            ZPICK,
            XPICK,
            POINT,
            SOLID,
        ):
            self.activate(None)

    def activate(self, index):
        super().activate(index)
        self._dots_on()

    def _dots_on(self):
        """The box's dots take clicks only while no selection box does (a dot in front of
        the edge being picked for an axis took the click)."""
        if getattr(self, "dots", None) is not None:
            try:
                self.dots.set_enabled(self.active_box is None)
            except Exception as exc:
                warn("setup: box points: %s" % exc)

    def picks_updated(self, index):
        super().picks_updated(index)
        if index == ZPICK and self.box_picks[ZPICK] and not self.box_picks[XPICK]:
            self.activate(XPICK)  # (Fusion asks for the second axis next)

    def pick_allowed(self, index, obj, short, body):
        if index == MODEL:
            return body is not self._solid()
        if index in (ZPICK, XPICK):
            return panels.element_kind(short) in ("faces", "edges")
        return True

    def _solid(self):
        picks = self.box_picks.get(SOLID) or []
        return picks[0][0] if picks and self.value("mode") == "solid" else None

    # -- reading the fields ----------------------------------------------------------------
    def read(self):
        stock = {
            "mode": self.value("mode"),
            "offset_mode": self.value("offset_mode"),
            "round_up": self.value("round_up"),
            "all": {k: self.value("all_" + k) for k in ("xn", "xp", "yn", "yp", "zn", "zp")},
        }
        for key in ("side", "top", "bottom", "width", "depth", "height", "diameter"):
            stock[key] = self.value(key)
        stock["inner_diameter"] = self.value("inner_diameter")
        stock["axis"] = self.value("axis")
        for axis, _name in AXIS_NAMES:
            stock[axis + "_position"] = self.value(axis + "_position")
            stock[axis + "_offset"] = self.value(axis + "_offset")
        wcs = {
            "orientation": self.value("orientation"),
            "flip_z": self.value("flip_z"),
            "flip_x": self.value("flip_x"),
            "origin": self.value("origin"),
            "box_point": [int(self.value("box_point_" + axis)) for axis, _n in AXIS_NAMES],
        }
        post = {
            "program": self.value("program"),
            "comment": self.value("comment"),
            "wcs_offset": int(self.value("wcs_offset")),
        }
        return {
            "operation_type": self.value("operation_type"),
            "stock": stock,
            "wcs": wcs,
            "post": post,
            "machine": dict(
                {key: float(self.value(key)) for key in core.MACHINE_KEYS},
                kind=self.value("machine"),
            ),
        }

    def apply(self):
        """Put the fields into the setup; returns the reason it cannot be, or None."""
        cam = _cam()
        try:
            options = self.read()
            cam.update_setup(
                self.setup,
                options,
                model_bodies=[b for b, _s in self.box_picks[MODEL] if bodies.alive(b)],
                z=list(self.box_picks[ZPICK]),
                x=list(self.box_picks[XPICK]),
                point=list(self.box_picks[POINT]),
                stock=self._solid(),
            )
        except core.CamError as exc:
            return str(exc)
        return None

    def _preview(self):
        if not bodies.alive(self.setup):
            return
        problem = self.apply()
        ui = _ui()
        ui.STATE["active"][self.doc.Name] = self.setup.Name
        ui.refresh_view(True)
        if problem:
            self.info.setText("")
            self._dots(None)
            self.say(problem, error=True)
            return
        try:
            frame = _cam().frame(self.setup)
        except core.CamError as exc:
            self.say(str(exc), error=True)
            return
        size = core.box_size(frame.stock_box)
        stock = frame.options["stock"]
        if stock["mode"] in core.CYLINDER_MODES:
            a = core.AXES[stock.get("axis") or "z"]
            across = size[(a + 1) % 3]
            bore = None
            if stock["mode"] == "fix_tube":
                bore = core.fmt(stock["inner_diameter"], 2)
            if a == 2:
                given = {"across": core.fmt(across, 2), "height": core.fmt(size[2], 2)}
                if bore is None:
                    what = tr("Stock round, {across} mm across and {height} mm high", **given)
                else:
                    what = tr(
                        "Stock tube, {across} mm across and {height} mm high (bore {bore} mm)",
                        bore=bore,
                        **given
                    )
            else:
                given = {
                    "axis": "XYZ"[a],
                    "across": core.fmt(across, 2),
                    "length": core.fmt(size[a], 2),
                }
                if bore is None:
                    what = tr(
                        "Stock round along {axis}, {across} mm across and {length} mm long", **given
                    )
                else:
                    what = tr(
                        "Stock tube along {axis}, {across} mm across and {length} mm long (bore "
                        "{bore} mm)",
                        bore=bore,
                        **given
                    )
        else:
            what = tr(
                "Stock {x} x {y} x {z} mm",
                x=core.fmt(size[0], 2),
                y=core.fmt(size[1], 2),
                z=core.fmt(size[2], 2),
            )
        self.info.setText(
            tr(
                "{stock}; origin at ({point}) in the design",
                stock=what,
                point=", ".join(core.fmt(c, 2) for c in frame.placement.Base),
            )
        )
        self._dots(frame)
        if frame.warnings:
            self.say(tjoin(" ", frame.warnings), error=True)
        elif self.active_box is not None:
            self.say(tr("Click on the model for the box that is blue."))
        else:
            self.say("")

    # -- the box's white dots ----------------------------------------------------------------
    def _dots(self, frame):
        origin = self.value("origin")
        wanted = frame is not None and origin in ("stock_point", "model_point")
        key = None
        if wanted:
            box = frame.stock_box if origin == "stock_point" else frame.model_box
            key = (
                origin,
                tuple(round(v, 4) for v in box),
                tuple(round(c, 4) for c in frame.placement.Base),
            )
        if key == self.dots_key:
            return
        self.dots_key = key
        if self.dots is not None:
            try:
                self.dots.remove()
            except Exception:
                pass
            self.dots = None
        if not wanted or self.view is None:
            return
        try:
            from . import handles3d, marker_core

            chosen = tuple(int(self.value("box_point_" + axis)) for axis, _n in AXIS_NAMES)
            dots = []
            for ix in (-1, 0, 1):
                for iy in (-1, 0, 1):
                    for iz in (-1, 0, 1):
                        point = frame.to_design(core.box_point(box, (ix, iy, iz)))
                        colour = (0.2, 0.75, 1.0) if (ix, iy, iz) == chosen else (0.95, 0.95, 0.95)
                        dots.append(((ix, iy, iz), point, colour))
            # one size on the screen at every zoom (marker_core), as they are clicked
            self.dots = handles3d.PointDots(
                self.view, dots, self._dot_picked, pixels=marker_core.BALL_RADIUS_PX
            )
            self._dots_on()
        except Exception as exc:
            warn("setup: box points: %s" % exc)

    def _dot_picked(self, key):
        try:
            if self._closed:
                return
            for (axis, _name), value in zip(AXIS_NAMES, key):
                self.put("box_point_" + axis, value)
            self.dots_key = None
            self.schedule()
        except Exception as exc:
            warn("setup: box point: %s" % exc)

    def handles_busy(self):
        if self.dots is not None and self.dots.clicked_recently():
            return True  # (the click on a dot is no pick of the face behind it)
        return super().handles_busy()

    def dot_point(self, index):
        """Where the dot of a box point is drawn (design coordinates; tests click it)."""
        if self.dots is None:
            return None
        for key, point, _colour, _material in self.dots.dots:
            if tuple(key) == tuple(index):
                return App.Vector(point)
        return None

    # -- OK / Cancel -------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        self.flush_picks()
        if not bodies.alive(self.setup):
            self.say(tr("The setup is gone (undone or deleted)."), error=True)
            return False
        problem = self.apply()
        if problem:
            self.say(problem, error=True)
            return False
        self.made = self.setup
        label = self.setup.Label
        self.finish_ok()
        log("%s %s" % ("edited" if self.editing else "made", label))
        ui = _ui()
        ui.set_active_setup(self.made)
        from . import manufacture_browser

        manufacture_browser.select_row(self.doc, self.made)
        return True

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done

    def cleanup(self):
        if self.dots is not None:
            try:
                self.dots.remove()
            except Exception:
                pass
            self.dots = None
        super().cleanup()


def open_setup(doc, setup=None):
    """New Setup, or Edit of `setup`."""
    if not commands.finish_open_dialog():
        return None
    cam = _cam()
    if setup is None and not cam.design_bodies(doc):
        commands.tell(tr("There is no solid body to machine yet: model the part in Design first."))
        return None
    try:
        panel = SetupPanel(doc, setup)
    except core.CamError as exc:
        _drop_step(doc)
        commands.tell(str(exc))
        return None
    except Exception as exc:
        _drop_step(doc)
        warn("setup: %s" % exc)
        return None
    return panels.open_panel(panel)


def _drop_step(doc):
    """A dialog that could not open leaves no undo step behind."""
    try:
        from . import preview, taskui

        current = taskui.current()
        if current is not None and getattr(current, "cam_dialog", False):
            current.cleanup()
            taskui.set_current(None)
        preview.end_transaction(doc, abort=True)
    except Exception as exc:
        warn("setup: %s" % exc)


COMMANDS = {}
