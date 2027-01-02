# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft with Fusion's dialog: Type Fixed Plane or Parting Line, Draft Sides One Side / Two
Side / Symmetric, faces of one or several bodies.

Pressing Draft with nothing selected opens the dialog, which waits for the Pull Direction:
click a flat face of the part, or one of the big origin squares shown while that box is blue
(or a plane in the browser). The pull direction is shown as a blue arrow; clicking the arrow
or the flip button next to the box turns it round.
  Fixed Plane    the faces turn about where they meet the plane picked as Pull Direction.
  Parting Line   the Parting Tool box takes the line the faces turn about: an origin square, a
                 plane, a flat face, edges of the part, a sketch (in the browser) or its
                 curves. Fix Parting Line keeps that line where it is (Move Parting Line is
                 not built: greyed with the reason).
The Faces box then takes the clicks: click the faces to tilt (click one again to drop it),
flat, round or free-form walls (the side of an extruded spline), also faces of other bodies
(one Draft step changes them all); Tangent Chain picks the faces
that continue a picked one smoothly. Draft Sides: One Side tilts the faces one way (Parting
Line: only the pull side of the line), Two Side splits them at the plane or line and tilts
each side away from it (Angle 1 toward the pull direction, Angle 2 the other way),
Symmetric the same with one angle. Drag the blue curved handle or type the angle; a positive
angle makes the part narrower toward the pull direction. Angle Mode (Fixed Plane): Relative adds
the angle to how each face leans now, Absolute measures it from the pull direction. Faces that cannot be tilted do not
light up. An angle dragged or typed past what the faces can take stops at the steepest one
that works and the dialog says so (Luca, 2026-10-21; Fusion refuses it: value_limits.py); a
draft that cannot be made otherwise (or an angle from a formula) is explained in the dialog
and OK waits.
A draft that takes long (free-form walls that cross) is made piece by piece, a little in each turn
of the event loop: the view turns meanwhile, another angle or Cancel stops it at once, and OK
closes the dialog when it is there (_worked_out, piecewise).

Built on FreeCAD's PartDesign::Draft (Fixed Plane, One Side) or Fission 180's DraftFeature
(drafting.py). Double-click the step in the timeline to edit it.
"""

import functools
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import (
    bodies,
    busy,
    commands,
    drafting,
    hole_common,
    log,
    modify_bodies,
    pickpanel,
    piecewise,
    preview,
    shape_checks,
    stood,
    taskui,
    ui_icon_path,
    value_limits,
    warn,
)
from . import plastic  # plastic rule defaults (plastic-1)
from .compat import QtCore, QtWidgets
from .taskui import DistanceField, ValueBoxes
from .i18n import tfmt, tjoin, tr, trn

PLANE_HELP = (
    tr("Pull Direction: click a flat face or an origin plane. The faces turn about it; the "
    "arrow shows which way the part is pulled out (click it to flip).")
)
PULL_HELP = (
    tr("Pull Direction: click a flat face or an origin plane; the arrow shows which way the "
    "part is pulled out (click it to flip).")
)
PARTING_HELP = (
    tr("Parting Tool: click an origin plane, a flat face, edges of the part or sketch curves "
    "(a whole sketch in the browser). The faces turn about where they meet it.")
)
FACES_HELP = tr("Click the faces to draft (click one again to drop it), also of other bodies.")
SEARCHING = tr("Finding the steepest angle that fits…")
WORKING = tr("Working out the drafted walls…")
CLOSING = tr("Working out the drafted walls. The dialog closes when they are done.")
AT_ONCE = 0.1  # seconds: a draft that takes longer is made piece by piece, a little in each turn
LONG_COST = 0.3  # seconds: what a draft made in pieces counts as (0.45 s of rest while held)
NO_MOVE = (
    tr("Not available yet: moving the parting line needs a step face where the two sides meet, "
    "which OpenCASCADE's draft does not make. Use Fix Parting Line.")
)


class ViewProviderDraft:
    """View provider of Fission 180's own draft (Two Side, Symmetric, Parting Line)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("draft")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        edit_draft(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        edit_draft(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


PULL_KEPT = (
    tr("That face is the pull direction: it stays, and is not drafted. To change the pull "
    "direction, click the Pull Direction box (or its x) first.")
)


class PullArrow(pickpanel.Arrow):
    """The blue arrow showing the pull direction, like Fusion's: clicking it flips the
    pull direction (as the flip button does). Grabbed by where it is on the screen
    (handles3d), so it takes the click also where it is drawn over the part."""

    def __init__(self, origin, direction, length, on_click):
        self.on_click = on_click
        super().__init__(origin, direction, 0.0, length, on_release=self._let_go)

    def _let_go(self, value):
        try:
            moved = self.value()
            self.set_value(0.0)  # it shows a direction: it never stays dragged away
            # a click (or a drag backwards) flips; a drag along it does nothing
            if abs(moved) < 0.25 * self.size or moved < 0:
                QtCore.QTimer.singleShot(0, self.on_click)
        except Exception as exc:
            warn("Draft pull arrow: %s" % exc)

    def tip(self):
        """A point on the arrow head (tests, hints)."""
        return self.tip_point() - self.direction * (0.15 * self.size)


TYPE_ITEMS = [
    (tr("Fixed Plane"), "fixed", True, tr("The faces turn about the plane you pick")),
    (tr("Parting Line"), "parting", True, tr("The faces turn about a parting line or plane")),
]
SIDE_ITEMS = [
    (tr("One Side"), "one", True, tr("Every picked face turns the same way")),
    (tr("Two Side"), "two", True, tr("The faces are split at the plane or line; each side has its angle")),
    (tr("Symmetric"), "symmetric", True, tr("Both sides tilt away from the plane or line by one angle")),
]
ANGLE_ITEMS = [
    (tr("Relative"), "relative", True, tr("The angle is added to how each face leans now")),
    (
        tr("Absolute"),
        "absolute",
        True,
        tr("The angle is measured from the pull direction, however the face leans now"),
    ),
]
MODE_ITEMS = [
    (tr("Fix Parting Line"), "fix", True, tr("The parting line stays where it is")),
    (tr("Move Parting Line"), "move", False, NO_MOVE),
]


def _as_it_stood(method):
    """For a method that works out what the step does (DraftPanel.as_for_step)."""

    @functools.wraps(method)
    def worked_out(self, *args, **kwargs):
        with self.as_for_step():
            return method(self, *args, **kwargs)

    return worked_out


class DraftPanel(pickpanel.PickPanel, value_limits.LimitedValues):
    title = tr("Draft")
    icon = "draft"
    last = None  # the most recent panel (tests and diagnostics)
    # the live picture follows every change at once (draft_live); the exact solid is built
    # once the changes rest (taskui.Panel.schedule), never while the mouse drags something
    REST_FIRST = True
    # The steepest angle that fits is looked for until it is exact (to the 0.1 deg step):
    # with the search's usual 1.5 s budget a part whose trial drafts take 0.3 s got a
    # different, too small "largest" angle from run to run (review finding DRAFT-1-F5). The
    # search runs in the background (the budget counts only its builds) or at OK.
    LIMIT_BUDGET = value_limits.BUDGET  # (every search is exact now: value_limits)

    def __init__(self, doc, feature=None, picks=None, body=None):
        super().__init__(doc, "Draft" if feature is None else "Edit Draft")  # no-tr (the undo step)
        DraftPanel.last = self
        try:
            drafting.BUSY.add(doc.Name)  # its steps are this dialog's to switch (drafting.mend)
        except Exception:
            pass
        self.target = feature
        self.editing = feature is not None
        self.plane_ref = None  # (object, element name or "")
        self.parting = []  # the parting tool: [(object, element name or "")]
        self.picked = []  # faces the user clicked, on self.base
        self.active = "plane"
        self.options = drafting.default_options()
        self.formula = ""
        self.formula2 = ""
        self.formula_error = ""
        self.handle = None
        self.arrow = None
        # Fusion shows the draft angle beside the angle disc; typed there it is taken like
        # the Angle field (a formula too).
        self.value_boxes = ValueBoxes(self, default="angle")
        self.planes = None  # the origin squares while a plane box takes the clicks
        self._chains = {}
        # the live picture while the angle handle is dragged (draft_live.py)
        self._live = None  # its Overlay
        self._live_key = None  # the picks and options its pictures were made for
        self._live_failed = None  # a key the picture could not be made for (not retried)
        self._live_hid = False  # the preview solid is hidden behind the picture
        # the live picture's key while the picks are refused whatever the angle (no picture
        # then: the refusal stays in sight, review finding DRAFT-1-F4)
        self._refused_for = None
        self._accepting = False  # OK is running: a limit search runs to its end at once
        self._ticking = False  # the preview's timer asks: a long draft may go on in the next turns
        self._work = None  # its value_limits.Background (the exact draft in pieces, _worked_out)
        self._worked = None  # what the last one that ended was for (its result is kept by drafting)
        self._work_line = None  # what the "it is working" line says of it (busy.aside)
        self._ok_waits = False  # OK was pressed meanwhile: it follows when all is there (_ok_now)
        self._long = False  # the last draft worked out was one of these (_tick)
        self._stands = False  # the steps in the design are the drafts asked for (_worked_out)
        self._place = 0  # goes up when the step takes the other parts from somewhere else (place_changed)
        self._sound_upto = {}  # picks and options -> the steepest angle found to give a sound solid
        self.limit_init()  # an angle past what the faces take stops at the steepest that works
        self.limits.budget = self.LIMIT_BUDGET
        if feature is not None:
            self.body = drafting.owner_body(feature)
            base, plane_ref, names, options, formula = drafting.read(feature)
            self.base = base
            self.plane_ref = plane_ref
            self.picked = list(names)
            self.options.update(options)
            self.parting = list(options.get("parting") or [])
            self.formula = formula or ""
            self.formula2 = options.get("formula2", "") or ""
            self.active = "faces" if plane_ref is not None else "plane"
            for follower in modify_bodies.followers_of(feature):  # the other bodies
                member = self.add_member(bodies.body_of(follower), follower.BaseFeature)
                link = follower.Faces
                member.picked = [s.lstrip("?") for s in (link[1] if link else []) if s]
                member.target = follower
        else:
            from . import shell_ui

            self.body, self.base = shell_ui.start_body(body)
            # plastic-1: a component with a plastic rule drafts by its angle
            plastic.apply_defaults(self.options, self.body, "draft")
        self._build()
        self.finish_layout()
        self.limit_label = value_limits.note_label()  # "Largest that fits here: ..."
        self.layout.addRow(self.limit_label)
        self._rows()
        try:
            self._start(picks or [])
        except Exception as exc:  # never leave a half-open dialog without a reason
            self.say("⚠ %s" % str(exc))
            warn("Draft could not start picking: %s" % exc)

    # -- layout -------------------------------------------------------------------------
    def _build(self):
        self.type = pickpanel.combo(TYPE_ITEMS, self.options.get("draft_type", "fixed"))
        self.type.currentIndexChanged.connect(self._type_changed)
        self.layout.addRow(tr("Type"), self.type)
        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        self.plane_box = hole_common.SelectionField(self, "plane", tr("Select"))
        self.flip = QtWidgets.QToolButton()
        self.flip.setText("⇅")
        self.flip.setCheckable(True)
        self.flip.setChecked(bool(self.options.get("flip")))
        self.flip.setToolTip(tr("Flip the pull direction"))
        self.flip.toggled.connect(self._flipped)
        line.addWidget(self.plane_box.widget, 1)
        line.addWidget(self.flip)
        self.layout.addRow(tr("Pull Direction"), row)
        self.parting_box = hole_common.SelectionField(self, "parting", tr("Select"))
        self.parting_label = QtWidgets.QLabel(tr("Parting Tool"))
        self.layout.addRow(self.parting_label, self.parting_box.widget)
        self.faces_box = hole_common.SelectionField(self, "faces", tr("Select"))
        self.layout.addRow(tr("Faces"), self.faces_box.widget)
        self.help = QtWidgets.QLabel(PLANE_HELP)
        self.help.setWordWrap(True)
        self.help.setStyleSheet("color: #9aa4b1;")
        self.layout.addRow(self.help)
        self.tangent = QtWidgets.QCheckBox()
        self.tangent.setChecked(bool(self.options.get("tangent", True)))
        self.tangent.setToolTip(tr("Also draft the faces that continue a picked face smoothly"))
        self.tangent.toggled.connect(self._tangent_toggled)
        self.layout.addRow(tr("Tangent Chain"), self.tangent)
        self.mode = pickpanel.combo(MODE_ITEMS, "fix")
        self.mode_label = QtWidgets.QLabel(tr("Parting Line Type"))
        self.layout.addRow(self.mode_label, self.mode)
        self.sides = pickpanel.combo(SIDE_ITEMS, self.options.get("sides", "one"))
        self.sides.currentIndexChanged.connect(self._sides_changed)
        self.layout.addRow(tr("Draft Sides"), self.sides)
        self.angle_mode = pickpanel.combo(ANGLE_ITEMS, self.options.get("angle_mode", "relative"))
        self.angle_mode.currentIndexChanged.connect(self._angle_mode_changed)
        self.angle_mode_label = QtWidgets.QLabel(tr("Angle Mode"))
        self.layout.addRow(self.angle_mode_label, self.angle_mode)
        self.angle = DistanceField(self.options["angle"], unit="deg", on_change=self._typed)
        self.angle.widget.setProperty("minimum", -89.9)
        self.angle.widget.setProperty("maximum", 89.9)
        self.angle_label = QtWidgets.QLabel(tr("Angle"))
        self.layout.addRow(self.angle_label, self.angle.widget)
        self.angle2 = DistanceField(
            self.options.get("angle2", self.options["angle"]), unit="deg", on_change=self._typed2
        )
        self.angle2.widget.setProperty("minimum", -89.9)
        self.angle2.widget.setProperty("maximum", 89.9)
        self.angle2_label = QtWidgets.QLabel(tr("Angle 2"))
        self.layout.addRow(self.angle2_label, self.angle2.widget)
        self.formula_label = QtWidgets.QLabel("")
        self.formula_label.setWordWrap(True)
        self.formula_label.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(self.formula_label)
        self._formula_inputs = [
            preview.FormulaInput(self, "angle", self.angle),
            preview.FormulaInput(self, "angle2", self.angle2),
        ]
        self._show_formula()

    def _rows(self):
        parting = self.type.currentData() == "parting"
        two = self.sides.currentData() == "two"
        for widget in (self.parting_label, self.parting_box.widget, self.mode_label, self.mode):
            widget.setVisible(parting)
        for widget in (self.angle_mode_label, self.angle_mode):  # (Fusion: Fixed Plane only)
            widget.setVisible(not parting)
        for widget in (self.angle2_label, self.angle2.widget):
            widget.setVisible(two)
        self.angle_label.setText(tr("Angle 1") if two else tr("Angle"))

    # -- starting -----------------------------------------------------------------------
    def _start(self, picks):
        if self.base is None:
            self.say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
            return
        planes = [(o, s) for o, s in picks if not s and drafting.is_plane_object(o)]
        faces = [(o, s) for o, s in picks if s.startswith("Face")]
        for obj, short in planes[:1]:
            self._set_plane((obj, ""))
        for obj, short in faces:
            self._add_face(obj, short)
        self.remember_later(self.target if self.editing else self.base)
        self.start_picking()
        self._activate(self.active if self.plane_ref is not None else "plane", schedule=False)
        self._picks_updated(schedule=False)
        if self.target is not None:
            self.show_preview(True)
        if self.plane_ref is not None and self.picked:
            self.schedule()

    # -- boxes ----------------------------------------------------------------------------
    def activate(self, name):
        self._activate(name)

    def _activate(self, name, schedule=True):
        if name == "parting" and self.type.currentData() != "parting":
            name = "faces"
        self.active = name
        self.plane_box.set_active(name == "plane")
        self.parting_box.set_active(name == "parting")
        self.faces_box.set_active(name == "faces")
        parting = self.type.currentData() == "parting"
        texts = {
            "plane": PULL_HELP if parting else PLANE_HELP,
            "parting": PARTING_HELP,
            "faces": FACES_HELP,
        }
        self.help.setText(texts.get(name, FACES_HELP))
        if name in ("plane", "parting"):
            self._show_planes()
        else:
            self._hide_planes()

    def _next_box(self):
        if self.plane_ref is None:
            return "plane"
        if self.type.currentData() == "parting" and not self.parting:
            return "parting"
        return "faces"

    def clear_field(self, name):
        if name == "plane":
            if self.plane_ref is not None:
                self.plane_ref = None
                self._activate("plane")
        elif name == "parting":
            self.parting = []
            self._activate("parting")
        else:
            self.picked = []
            for member in list(self.members):
                self.drop_member(member.body)
        self._sync()
        self._picks_updated()

    def _show_planes(self):
        if self.planes is not None or self.body is None or self._closed:
            return
        try:
            from . import sketch_ui

            self.planes = sketch_ui.PlanePicker(
                Gui.ActiveDocument.ActiveView,
                self.body,
                lambda plane: QtCore.QTimer.singleShot(0, lambda: self._square_clicked(plane)),
            )
        except Exception as exc:
            self.planes = None
            warn("Draft: origin planes unavailable: %s" % exc)

    def _hide_planes(self):
        if self.planes is not None:
            self.planes.remove()
            self.planes = None

    def _square_clicked(self, plane):
        try:
            if self._closed:
                return
            if self.active == "plane":
                self._set_plane((plane, ""))
            elif self.active == "parting":
                self._set_parting_plane((plane, ""))
            else:
                return
            self._sync()
            self._picks_updated()
        except Exception as exc:
            warn("Draft plane: %s" % exc)

    # -- the picks (PickPanel calls these) ---------------------------------------------------
    def chain(self, name):
        if not self.tangent.isChecked() or self.base is None:
            return [name]
        if name not in self._chains:
            try:
                self._chains[name] = drafting.tangent_faces(self.base.Shape, [name])
            except Exception:
                self._chains[name] = [name]
        return self._chains[name]

    def names(self):
        """The faces drafted: the picks with their tangent chains (never the plane face)."""
        found = []
        plane_face = self.plane_ref[1] if self.plane_ref is not None else None
        for pick in self.picked:
            for name in self.chain(pick):
                if name not in found and name != plane_face:
                    found.append(name)
        return found

    def member_names(self, member):
        found = []
        for pick in member.picked:
            if self.tangent.isChecked():
                if pick not in member.chains:
                    try:
                        member.chains[pick] = drafting.tangent_faces(member.base.Shape, [pick])
                    except Exception:
                        member.chains[pick] = [pick]
                chain = member.chains[pick]
            else:
                chain = [pick]
            for name in chain:
                if name not in found:
                    found.append(name)
        return found

    def shown(self):
        entries = []
        if self.base is None:
            return entries
        names = list(self.names())
        if self.plane_ref is not None:
            obj, sub = self.plane_ref
            if sub and obj is self.base:
                names = [sub] + names
            elif not sub:
                entries.append((obj, []))
        for obj, sub in self.parting:
            if obj is self.base and sub:
                names.append(sub)
            elif not sub:
                entries.append((obj, []))
            else:
                entries.append((obj, [sub]))
        if names:
            entries.insert(0, (self.base, names))
        for member in self.members:
            member_names = self.member_names(member)
            if member_names:
                entries.append((member.base, member_names))
        return entries

    def as_for_step(self, step=None):
        """In this block the other parts stand where they stood for the step that is edited (`step`: for the one of
        another body), so that the dialog works out what the step does (stood.py). A new step: where they stand now."""
        return stood.for_dialog(step or self.target)

    def place_changed(self):
        """The step goes on with the parts where they stand now (stood_ui.py): what was found out before is of the
        other place."""
        self._place += 1
        self._sound_upto.clear()
        self._update_handles()

    @_as_it_stood
    def _pull(self):
        if self.plane_ref is None:
            return None
        try:
            return drafting.pull_direction(self.plane_ref, self.flip.isChecked(), self.base)
        except drafting.DraftError:
            return None

    def _flat(self, obj, short):
        try:
            from . import flat_faces

            return flat_faces.flat(obj.Shape.getElement(short))
        except Exception:
            return False

    def _other_body(self, obj):
        """(body, base) when `obj` is the solid of another body and the dialog may still
        move there (nothing picked yet, not editing): Fusion drafts any body's faces."""
        if self.editing or self.plane_ref is not None or self.picked or self.members:
            return None
        body = drafting.owner_body(obj)
        if body is None or body is self.body:
            return None
        base = drafting.solid_base(body)
        if base is None or obj is not base:
            return None
        return body, base

    def _joinable(self, obj):
        """(body, base) of another body whose faces join this Draft step (the pull direction
        and some faces are picked already)."""
        if self.active != "faces" or self.plane_ref is None:
            return None
        body = drafting.owner_body(obj)
        if body is None or body is self.body:
            return None
        member = self.member(body)
        if member is not None:
            return (body, member.base) if obj is member.base else None
        base = modify_bodies.base_for(self.target, body)
        if base is None or obj is not base or base.Shape.isNull() or not base.Shape.Solids:
            return None
        return body, base

    def _follow(self, body, base):
        self._hide_planes()
        self.switch_body(body, base)
        self._chains = {}
        pickpanel.activate(body)
        if self.active in ("plane", "parting"):
            self._show_planes()

    def allow(self, obj, short):
        if self.base is None or obj is None:
            return False
        if self.active == "parting":
            return self._allow_parting(obj, short)
        if not short or drafting.is_plane_object(obj):
            if not drafting.is_plane_object(obj):
                return False
            # A construction or origin plane is a pull direction: the Pull Direction box
            # takes it. In the Faces box a plane drawn in front of the part lets the click
            # through to the face behind it (selection_ui._behind_glyphs; known issue
            # "Construction geometry can be in the way": it became the pull direction). The
            # pull plane chosen stays shown selected (_sync).
            # (another part's plane too: it was refused without a word)
            if self.active == "plane":
                return True
            return bool(getattr(self, "_syncing", False)) and self._is_pull_plane(obj)
        if not short.startswith("Face"):
            return False
        if self.plane_ref is not None and obj is self.plane_ref[0] and short == self.plane_ref[1]:
            return True  # the plane face stays shown (and a click on it drops it)
        member = self.member_of_object(obj)
        if member is not None:
            pull = self._member_pull(member)
            return pull is None or not drafting.why_not(member.base.Shape, short, pull)
        if obj.Name != self.base.Name:
            if self._joinable(obj) is not None:
                return True
            if self._other_body(obj) is None:
                return False
            return self.active != "plane" or self._flat(obj, short)
        if self.active == "plane":
            return self._flat(obj, short)
        pull = self._pull()
        if pull is None:
            return True
        return not drafting.why_not(self.base.Shape, short, pull, self.plane_ref)

    def _is_pull_plane(self, obj):
        return self.plane_ref is not None and obj is self.plane_ref[0] and not self.plane_ref[1]

    def _allow_parting(self, obj, short):
        if drafting.is_plane_object(obj):
            return True
        if not short:
            return obj.TypeId == "Sketcher::SketchObject"
        if obj.TypeId == "Sketcher::SketchObject":
            return short.startswith("Edge")
        if obj is not self.base:
            return False
        if short.startswith("Edge"):
            return True
        return short.startswith("Face") and self._flat(obj, short)

    def picks_changed(self, added, dropped):
        changed = False
        for obj, short, _point in dropped:
            if (
                self.plane_ref is not None
                and obj is self.plane_ref[0]
                and short == (self.plane_ref[1] or "")
            ):
                if short and self.active != "plane":
                    # The pull direction's face clicked while faces are being picked: it
                    # stays the pull direction (the book parity report, Play Brick: "after
                    # picking the pull face ... a face sometimes did nothing", "cleared the
                    # pull direction": the click dropped it and made Pull Direction the
                    # active box, so the next face clicked became the pull direction
                    # instead of a face to draft). Fusion's two boxes are two selections: a
                    # click for one never empties the other. Said next to the pointer.
                    commands.tell(PULL_KEPT)
                elif short:  # a whole plane object stays (it is only shown selected)
                    self.plane_ref = None
                    self._activate("plane", schedule=False)
                    changed = True
            elif (obj, short) in self.parting or any(
                o is obj and s == short for o, s in self.parting
            ):
                if short:
                    self.parting = [
                        (o, s) for o, s in self.parting if not (o is obj and s == short)
                    ]
                    changed = True
            elif obj is self.base and short.startswith("Face"):
                changed = self._drop(short) or changed
            elif short.startswith("Face") and self.member_of_object(obj) is not None:
                changed = self._drop_member_face(self.member_of_object(obj), short) or changed
        for obj, short, _point in added:
            if self.active == "parting":
                changed = self._toggle_parting((obj, short)) or changed
                continue
            if short.startswith("Face") and obj is not self.base:
                follow = self._other_body(obj)
                if follow is not None:
                    self._follow(*follow)
            if not short:
                if drafting.is_plane_object(obj):
                    changed = self._set_plane((obj, "")) or changed
            elif short.startswith("Face") and obj is self.base:
                if self.active == "plane":
                    if self._flat(obj, short):
                        changed = self._set_plane((obj, short)) or changed
                else:
                    changed = self._add_face(obj, short) or changed
            elif short.startswith("Face") and self.active == "faces":
                changed = self._add_member_face(obj, short) or changed
        if changed:
            self._picks_updated(schedule=False)
        return changed

    def _set_plane(self, ref):
        obj, sub = ref
        if obj is not self.base and sub:
            return False
        if self.plane_ref is not None and self.plane_ref[0] is obj and self.plane_ref[1] == sub:
            return False
        self.plane_ref = ref
        self.picked = [p for p in self.picked if p != sub]
        if self.active == "plane":
            self._activate(self._next_box(), schedule=False)
        return True

    def _set_parting_plane(self, ref):
        self.parting = [ref]
        self._activate("faces", schedule=False)
        return True

    def _toggle_parting(self, ref):
        obj, sub = ref
        if not self._allow_parting(obj, sub):
            return False
        whole = not sub or sub.startswith("Face")
        for o, s in self.parting:
            if o is obj and s == sub:
                self.parting = [(a, b) for a, b in self.parting if not (a is obj and b == sub)]
                return True
        if whole or any(not s or s.startswith("Face") for _o, s in self.parting):
            self.parting = [ref]  # a plane, a face or a whole sketch is the whole tool
        else:
            self.parting.append(ref)
        if whole:
            self._activate("faces", schedule=False)
        return True

    def _add_face(self, obj, short):
        name = pickpanel.match_face(self.base, obj, short) if obj is not self.base else short
        if not name:
            return False
        pull = self._pull()
        if pull is not None:
            reason = drafting.why_not(self.base.Shape, name, pull, self.plane_ref)
            if reason:
                self.help.setText(reason)
                return False
        if name in self.picked or name in self.names():
            return False
        self.picked.append(name)
        return True

    def _member_pull(self, member):
        pull = self._pull()
        if pull is None:
            return None
        return modify_bodies.vector_between(pull, self.base, member.base)

    def _add_member_face(self, obj, short):
        join = self._joinable(obj)
        if join is None:
            return False
        member = self.add_member(*join)
        pull = self._member_pull(member)
        if pull is not None:
            reason = drafting.why_not(member.base.Shape, short, pull)
            if reason:
                self.help.setText(reason)
                return False
        if short in member.picked or short in self.member_names(member):
            return False
        member.picked.append(short)
        return True

    def _drop_member_face(self, member, name):
        before = len(member.picked)
        member.picked = [
            p
            for p in member.picked
            if name not in (member.chains.get(p, [p]) if self.tangent.isChecked() else [p])
        ]
        if not member.picked:
            self.drop_member(member.body)
        return len(member.picked) != before

    def _drop(self, name):
        before = len(self.picked)
        self.picked = [p for p in self.picked if name not in self.chain(p)]
        return len(self.picked) != before

    def _picks_updated(self, schedule=True):
        self.limit_cancel()  # a search for the old picks
        self.limits.note = ""  # a limit found for the old picks no longer applies
        self._hide_live()  # it shows the old picks
        if self.plane_ref is not None:
            self.plane_box.set_text(drafting.plane_label(self.plane_ref))
        else:
            self.plane_box.set_text("")
        self.parting_box.set_text(drafting.parting_label(self.parting))
        count = len(self.names()) + sum(len(self.member_names(m)) for m in self.members)
        text = trn("{n} face", "{n} faces", count) if count else ""
        if self.members:
            here = trn("{n} body", "{n} bodies", len(self.members) + 1)
            text = tfmt("{faces} ({bodies})", faces=text, bodies=here)
        self.faces_box.set_text(text)
        self._update_handles()
        if schedule:
            self.schedule()

    def _tangent_toggled(self, *_):
        self.options["tangent"] = self.tangent.isChecked()
        self._chains = {}
        for member in self.members:
            member.chains = {}
        self._sync()
        self._picks_updated()

    def _flipped(self, *_):
        try:
            self.options["flip"] = self.flip.isChecked()
            self.limit_cancel()
            self._hide_live()
            self._update_handles()
            self.schedule()
        except Exception as exc:
            warn("Draft flip: %s" % exc)

    def _arrow_clicked(self):
        """Fusion: clicking the pull direction arrow flips it."""
        try:
            if not self._closed and self.plane_ref is not None:
                self.flip.toggle()  # -> _flipped()
        except Exception as exc:
            warn("Draft flip: %s" % exc)

    def _type_changed(self, *_):
        try:
            self.options["draft_type"] = self.type.currentData()
            self._rows()
            if self.options["draft_type"] == "parting" and not self.parting:
                if self.plane_ref is not None:
                    self._activate("parting", schedule=False)
            elif self.active == "parting":
                self._activate("faces", schedule=False)
            self._picks_updated()
        except Exception as exc:
            warn("Draft Type: %s" % exc)

    def _sides_changed(self, *_):
        try:
            self.options["sides"] = self.sides.currentData()
            self._rows()
            self.limit_cancel()
            self._hide_live()
            self._update_handles()
            self.schedule()
        except Exception as exc:
            warn("Draft Sides: %s" % exc)

    def _angle_mode_changed(self, *_):
        try:
            self.options["angle_mode"] = self.angle_mode.currentData()
            self.limit_cancel()
            self._hide_live()
            self._update_handles()
            self.schedule()
        except Exception as exc:
            warn("Draft Angle Mode: %s" % exc)

    # -- values -------------------------------------------------------------------------------
    def _typed(self, value):
        value = self._limit_typed("angle", self.angle, value, self.formula)
        self.options["angle"] = value
        if self.handle is not None:
            try:
                self.handle.set_angle(value)
            except Exception:
                pass
        self._show_live()
        self.schedule()

    def _typed2(self, value):
        value = self._limit_typed("angle2", self.angle2, value, self.formula2)
        self.options["angle2"] = value
        self._show_live()
        self.schedule()

    def _limit_typed(self, what, field, value, formula):
        """A typed angle held at the steepest one known to work (not a formula's)."""
        held = self.limit_edit(what, value, "formula" if formula else "typed")
        if held != value:  # the box shows it now, or once it is left
            value_limits.show_held(self.limit_shower, what, field, value, held)
        return held

    def _turned(self, degrees, released=False):
        """The angle handle turned (on_drag) or was let go (released). The handle and the
        boxes take the angle at once and the live picture shows it (draft_live, a few ms);
        the exact solid is built once the mouse rests or is let go (taskui.Panel.schedule
        with settle), never between two mouse moves."""
        try:
            self._turned_now(degrees, released)
        except Exception as exc:
            warn("Draft angle handle: %s" % exc)

    def _turned_now(self, degrees, released):
        value = round(max(-89.9, min(89.9, degrees)), 1)
        held = self.limit_edit("angle", value, "dragged")
        if held != value:
            value = held
            if self.handle is not None:
                self.handle.set_angle(value)  # the handle stops at the steepest angle
        elif released and abs(value - degrees) > 0.05 and self.handle is not None:
            self.handle.set_angle(value)  # turned past what a draft can be: back to the limit
        changed = abs(float(self.options.get("angle", 0.0)) - value) > 1e-12
        self.options["angle"] = value
        self.angle.set_value(value)
        if self.formula:
            self.formula = ""  # a drag gives a plain number
            self._show_formula()
            changed = True
        if changed:
            self._show_live()
            self.schedule(settle=True)
        elif self.limits.note and not self.error:
            self.show_status()  # held at the limit: nothing to rebuild
        if released:
            self.settle_now()  # let go: the exact solid now, not after the pause

    # -- angles past what fits (value_limits.LimitedValues) ------------------------------------
    def limit_unit(self, what):
        return "deg"

    def limit_key(self, what):
        options = self._spec_options()
        options.pop(what, None)
        plane = (self.plane_ref[0], self.plane_ref[1]) if self.plane_ref else None
        return value_limits.make_key(
            "draft",
            self.base.Shape if self.base is not None else None,
            plane,
            self.names(),
            [(m.body.Name, self.member_names(m)) for m in self.members],
            options,
            self._place,
            what,
        )

    def limit_works(self, what):
        options = self._spec_options()
        plane_ref, base, names = self.plane_ref, self.base, list(self.names())
        members = self._of_members()

        def works(value):
            trial = dict(options)
            trial[what] = value
            # built the way the step builds it (FreeCAD's Draft or Fission 180's own)
            with self.as_for_step():
                drafting.trial(base.Shape, plane_ref, names, trial, base)
            for shape, member_names, spec in self._drafts_of(members, plane_ref, trial):
                drafting.draft_shape(shape, member_names, spec)
            return True

        return works

    def limit_pieces(self, what):
        options = self._spec_options()

        def pieces(value):
            tried = self._tried(dict(options, **{what: value}))
            yield from piecewise.in_turns(tried, first=AT_ONCE)

        return pieces

    def limit_value(self, what):
        return float(self.options.get(what, 0.0))

    def limit_name(self, what):
        """What the note calls an angle held when it names it (both sides held at once)."""
        return tr("Angle 2") if what == "angle2" else tr("Angle")

    def limit_in_use(self, what):
        """The second angle counts only in a Two Side draft."""
        return what != "angle2" or self.options.get("sides") == "two"

    def limit_set(self, what, value):
        self.options[what] = value
        field = self.angle if what == "angle" else self.angle2
        value_limits.show_held(self.limit_shower, what, field, field.value(), value)
        if what == "angle" and self.handle is not None:
            try:
                self.handle.set_angle(value)
            except Exception:
                pass

    def limit_keep(self):
        return self.base.Shape if self.base is not None else None

    def _collect(self):
        self.options["flip"] = self.flip.isChecked()
        self.options["tangent"] = self.tangent.isChecked()
        self.options["draft_type"] = self.type.currentData()
        self.options["sides"] = self.sides.currentData()
        self.options["parting_mode"] = self.mode.currentData() or "fix"
        self.options["parting"] = list(self.parting)
        if not self.formula:
            self.options["angle"] = self.limit_held("angle", self.angle.value())
        if not self.formula2:
            self.options["angle2"] = self.limit_held("angle2", self.angle2.value())

    def formula_typed(self, key, text, value):
        self.formula_error = ""
        if key == "angle2":
            self.formula2 = text
            self._show_formula()
            self._typed2(value)
            return
        self.formula = text
        self._show_formula()
        self._typed(value)

    def formula_cleared(self, key):
        self.formula_error = ""
        if key == "angle2":
            if self.formula2:
                self.formula2 = ""
                self._show_formula()
            self._typed2(self.angle2.value())
            return
        if self.formula:
            self.formula = ""
            self._show_formula()
        self._typed(self.angle.value())

    def formula_failed(self, key, text):
        self.formula_error = text
        self.show_status()

    def _show_formula(self):
        rows = []
        if self.formula:
            rows.append(tr("Angle = {formula}", formula=self.formula))
        if self.formula2:
            rows.append(tr("Angle 2 = {formula}", formula=self.formula2))
        self.formula_label.setText(tjoin("\n", rows))

    # -- handles ----------------------------------------------------------------------------
    def _remove_handles(self):
        for item in (self.handle, self.arrow):
            if item is not None:
                try:
                    item.remove()
                except Exception:
                    pass
        self.handle = self.arrow = None

    @property
    def arrows(self):
        return [self.handle] if self.handle is not None else []

    def live_handles(self):
        return [x for x in (self.handle, self.arrow) if x is not None]

    @_as_it_stood
    def _hinge_point(self, shape):
        """A point of the line the first face turns about (Parting Line: on the parting
        tool), in the body's coordinates; None for the fixed plane's own point."""
        if self.type.currentData() != "parting" or not self.parting:
            return None
        try:
            spec = drafting.build_spec(self.plane_ref, self._spec_options(), self.base)
            if spec["plane"] is not None:
                return spec["plane"][0]
            import Part

            face = shape.getElement(self.names()[0])
            pairs = spec["curves"].distToShape(Part.Vertex(face.CenterOfMass))[1]
            return pairs[0][0]
        except Exception:
            return None

    def _spec_options(self):
        options = dict(self.options)
        options["parting"] = list(self.parting)
        return options

    @_as_it_stood
    def _update_handles(self):
        self._remove_handles()
        if self.base is None or self.plane_ref is None or self._closed:
            return
        try:
            self._collect()
            placement = self.body.getGlobalPlacement() if self.body else App.Placement()
            shape = self.base.Shape
            diag = shape.BoundBox.DiagonalLength
            pull = drafting.pull_direction(self.plane_ref, self.options["flip"], self.base)
            point, _axis, _out = drafting.plane_frame(self.plane_ref, self.base)
            if not self.plane_ref[1]:
                center = shape.BoundBox.Center
                point = center - pull * (center - point).dot(pull)
            point = self._arrow_foot(shape, point, pull, placement)
            self.arrow = PullArrow(
                placement.multVec(point),
                placement.Rotation.multVec(pull),
                max(4.0, min(diag * 0.25, 40.0)),
                self._arrow_clicked,
            )
            if not self.names():
                return
            frame = drafting.handle_frame(
                shape,
                self.plane_ref,
                self.names(),
                self.options,
                self._hinge_point(shape),
                self.base,
            )
            if frame is None:
                return
            pivot, axis, zero = frame
            from .extrude_ui import AngleDragger

            radius = max(3.0, min(diag * 0.18, 30.0))
            self.handle = AngleDragger(
                placement.multVec(pivot),
                placement.Rotation.multVec(axis),
                placement.Rotation.multVec(zero),
                float(self.options.get("angle", 0.0)),
                radius,
                radius * 0.12,
                on_drag=self._turned,
                on_release=lambda d: self._turned(d, True),
            )
            hole_common.on_top(self.handle.root)
            # a dragged angle past a limit found is held there: the disc's snaps leave it alone
            self.handle.hold = lambda d: self.limit_held(
                "angle", round(max(-89.9, min(89.9, d)), 1)
            )
            field = self.angle
            self.value_boxes.attach(
                self.handle,
                "angle",
                lambda: field.widget.text(),
                lambda text: self._box_typed("angle", text),
            )
        except Exception as exc:
            warn("Draft handles unavailable: %s" % exc)

    def _box_typed(self, key, text):
        if self._closed:
            return
        for formula in self._formula_inputs:
            if formula.key == key:
                formula.take(text)
                return

    def _arrow_foot(self, shape, point, pull, placement):
        """Where the pull arrow stands: on the plane, just beside the part (at the corner
        of its outline seen furthest left). Over the part it covered the faces to click,
        and it takes the clicks itself (they flip it)."""
        box = shape.BoundBox
        corners = [
            App.Vector(x, y, z)
            for x in (box.XMin, box.XMax)
            for y in (box.YMin, box.YMax)
            for z in (box.ZMin, box.ZMax)
        ]
        on_plane = [c - pull * (c - point).dot(pull) for c in corners]
        middle = box.Center - pull * (box.Center - point).dot(pull)
        try:
            view = Gui.ActiveDocument.ActiveView
            corner = min(on_plane, key=lambda c: view.getPointOnViewport(placement.multVec(c))[0])
        except Exception:
            corner = on_plane[0]
        out = corner - middle
        if out.Length < 1e-9:
            return point
        out.normalize()
        return corner + out * max(1.0, box.DiagonalLength * 0.06)

    # -- preview --------------------------------------------------------------------------
    def _ready(self):
        """What is still missing before a preview can be made ('' when nothing)."""
        if self.plane_ref is None:
            return tr("Pick the pull direction first: a flat face or an origin plane.")
        if self.type.currentData() == "parting" and not self.parting:
            return tr("Pick the parting tool: a plane, a flat face, edges or sketch curves.")
        if not self.names():
            return tr("Pick the faces to draft.")
        return ""

    def _preview(self):
        """The exact preview (the step built in the document); the live picture goes (it
        stays while the steepest angle that fits is still being looked for)."""
        built = None
        try:
            built = self._build_preview()
        finally:
            if built is not False:
                self._hide_live()

    def _tick(self):
        self._ticking = True
        try:
            super()._tick()
        finally:
            self._ticking = False
        if self._long:
            # only a part of such a draft was in this preview: the next one waits for the hand to rest
            # as after a slow preview (a single call of OpenCASCADE can still hold up the mouse)
            self._preview_cost = max(getattr(self, "_preview_cost", None) or 0.0, LONG_COST)
            if taskui.button_held():
                self._held_cost = self._preview_cost
        self._ok_now()

    def schedule(self, settle=False):
        self._ok_waits = False  # (something was changed after OK: it is asked again)
        super().schedule(settle)

    def _build_preview(self):
        """Build the preview; False when it waits for the search of the steepest angle that
        fits (value_limits.Background) or for a long draft (_worked_out), which preview again
        when they end."""
        if self.limit_searching() and not self._closed:
            return False  # the search's end previews the angle then
        value_limits.busy(self, False)  # the preview after a search: this one
        if self._closed or self.base is None:
            return None
        self._collect()
        if self.formula_error:
            self._drop_work()
            self.show_status()
            return
        names = self.names()
        if self._ready():
            self._drop_work()
            self.error = None
            if self.target is not None and not self.editing:
                target, self.target = self.target, None
                self._looks.restore()
                self._ghost = False
                drafting.remove(target)
                for member in self.members:
                    member.target = None
                self.quiet_recompute()
                self.prepare_display()
                self.show_members()
            self.show_preview(False)
            self.show_status()
            return
        try:
            with self.as_for_step():
                drafting.check(self.base.Shape, self.plane_ref, names, self.options, self.base)
        except drafting.DraftError as exc:
            reason = str(exc)
            # The handle may reach Draft's own 89.9 degree stop: a dragged / typed angle there
            # is held at the steepest one the faces take, like any angle that is too steep.
            steep = "between -89.9 and 89.9" in reason
            held = None
            if steep:
                held = self._limit_refuse("too steep: " + reason)  # no-tr (what the search knows)
            if held == "again":
                return self._build_preview()
            if held == "later":
                return self._searching()
            self._drop_work()
            self.error = reason
            self._note_refusal()
            self.show_status()
            return
        if not self._worked_out(self._ticking):
            return False
        self.error = None
        if self.target is None:
            self.target = drafting.make(
                self.body,
                self.base,
                self.plane_ref,
                names,
                self.options,
                formula=self.formula,
                formula2=self.formula2,
            )
        else:
            new = drafting.update(
                self.target,
                self.base,
                self.plane_ref,
                names,
                self.options,
                self.formula,
                self.formula2,
                own=drafting.is_own(self.target) if self._stands else None,
            )
            if new is not self.target:
                self._looks.restore()
                self._ghost = False
                self.target = new
        self._sync_members()
        self.quiet_recompute()
        self.follow_later()
        if drafting.is_draft(self.target) and not drafting.is_own(self.target):
            self.error = self._native_refusal(names)
            if self.error and not self._own_ahead():
                return self._searching(WORKING)
            if self.error:
                self.error = self._own_instead(names, self.error)
        elif _failed(self.target):
            self.error = drafting.friendly(_status(self.target))
        if not self.error:
            for member in self.members:
                if member.target is not None and _failed(member.target):
                    self.error = tfmt("{body}: {problem}", body=member.body.Label, problem=_status(member.target))
                    break
        held = self._limit_refuse(self.error) if self.error else None
        if held == "again":
            return self._build_preview()  # held at the steepest angle that works: preview that
        if held == "later":
            return self._searching()  # looked for one build at a time; it previews when found
        if self.error:
            self.error = self.limit_hint(self.error)
        else:
            self.limit_good()
        self._note_refusal()
        self.show_preview(True)
        self.show_status()
        self._live_soon()

    # -- a long draft, piece by piece --------------------------------------------------------------
    @_as_it_stood
    def _own_drafts(self, options, own=None):
        """[(shape, face names, spec)] of what this dialog's steps draft with Fission 180's own draft, or may
        (drafting.may_be_own: nothing is built to find out). `own`: whether the step picked in does, when known."""
        ref, names = self.plane_ref, self.names()
        if own is None:
            probe = self.target is not None and drafting.is_own(self.target)  # (as drafting.update asks)
            made = self.target is not None and drafting.has_plane(self.target, ref)
            own = drafting.may_be_own(options, self.base.Shape, ref, names, probe, self.base, made)
        parts = [(self.base, names, self.target)] if own else []
        return self._drafts_of(parts + self._of_members(), ref, options)

    def _tried(self, options):
        """In pieces: what limit_works() builds with these options, kept by drafting for when it asks."""
        ref, names, base = self.plane_ref, list(self.names()), self.base
        pieces = drafting.trial.pieces(base.Shape, ref, names, options, base)
        while True:
            try:
                with self.as_for_step():  # (in each piece: between two the window goes on)
                    next(pieces)
            except StopIteration:
                break
            except drafting.DraftError:
                return
            yield
        yield from drafting.draft_all(self._own_drafts(options, own=False))

    def _of_members(self):
        """[(step drafted, face names, draft step)] of the other bodies."""
        return [(m.base, list(self.member_names(m)), m.target) for m in self.members]

    def _drafts_of(self, parts, ref, options):
        """[(shape, face names, spec)] of `parts` ([(step drafted, face names, draft step or None)])."""
        drafts = []
        for base, names, step in parts:
            if names:
                with self.as_for_step(step):
                    drafts.append((base.Shape, list(names), drafting.build_spec(ref, options, base)))
        return drafts

    def _worked_out(self, in_turns):
        """True when the steps can be computed without holding up the window. A free-form wall that crosses another
        takes many seconds: it is drafted here before the design is touched, a few pieces in each turn, and drafting
        keeps the solid (or why there is none) for the step. False meanwhile: the picture that follows the angle stays,
        and the preview comes when it is done. Another angle drops it. Not `in_turns`: what is left is done at once.
        """
        self._stands = False
        if self._closed:
            return True
        try:
            drafts = self._own_drafts(self._spec_options())
            left = [d for d in drafts if not drafting.known(*d)]
            key = [drafting._result_key(*d) for d in drafts]
            self._stands = self._made_already(key)
            if not left or None in key or self._stands:
                self._drop_work()
                return True
        except Exception as exc:
            warn("Draft, in pieces: %s" % exc)
            return True
        work = self._work
        if work is not None and not work.done and work.key == key:
            if in_turns:
                return False
            work.finish()
            return True
        self._drop_work()
        if not in_turns or key == self._worked:
            return True
        return self._begin(drafting.draft_all(left), key)

    def _own_ahead(self):
        """FreeCAD's Draft has just refused: True when it is known what Fission 180's own draft makes of it. Else that
        is worked on from now, piece by piece (it can take seconds), and the preview comes when it is done."""
        if self._closed or not self._ticking:
            return True
        try:
            options = self._spec_options()
            drafts = self._own_drafts(options, own=True)
            key = [drafting._result_key(*d) for d in drafts]
            if None in key or key == self._worked or drafting.known(*drafts[0]):
                return True
        except Exception as exc:
            warn("Draft, in pieces: %s" % exc)
            return True
        self._drop_work()
        return self._begin(self._tried(options), key)

    def _begin(self, pieces, key):
        """`pieces` for a moment: True when that was all. Else the rest is done in the next turns (_work_done)."""
        began = time.perf_counter()
        try:
            for _piece in pieces:
                if time.perf_counter() - began >= AT_ONCE:
                    break
            else:
                self._long = False
                return True
        except Exception as exc:  # (not a refusal: the step meets it too, and says so)
            warn("Draft, in pieces: %s" % exc)
            return True
        self._work = value_limits.Background(
            lambda _clock: piecewise.in_turns(pieces), self._work_done, key, self._dragging
        )
        self._long = True
        self._work.start()
        self._work_line = busy.aside(tr("Draft: working out the walls"))
        self.error = None
        self.limits.note = WORKING
        self.say("")
        return False

    def _made_already(self, key):
        """True when the steps in the design are these very drafts and stand: nothing will be computed (a dialog that
        opens on them)."""
        lead = self.target
        followers = [m.target for m in self.members]
        if any(obj is None or _failed(obj) or "Touched" in obj.State for obj in [lead] + followers):
            return False
        base, ref, names, options, _formula = drafting.read(lead)
        if base is not self.base or ref is None:
            return False
        parts = [(base, names, lead)] if drafting.is_own(lead) else []
        for obj in followers:
            link = obj.Faces
            parts.append((obj.BaseFeature, [s.lstrip("?") for s in (link[1] if link else []) if s], obj))
        return [drafting._result_key(*d) for d in self._drafts_of(parts, ref, options)] == key

    def _work_done(self, _result):
        """A long draft is there: the preview takes it."""
        self._worked = self._work.key
        self._end_words()
        if not self._closed and not self._accepting:
            self._limit_searched(None)

    def _drop_work(self):
        work, self._work = self._work, None
        if work is not None and not work.done:
            work.cancel()
        self._end_words()

    def _end_words(self):
        line, self._work_line = self._work_line, None
        if line is not None:
            busy.end(line)
        if self.limits.note in (WORKING, CLOSING):
            self.limits.note = ""

    def _ok_in_turns(self):
        """OK before a long draft is there: True when it goes on in pieces, the dialog open until then (Cancel stops
        it, another value takes OK back) and closed by _ok_now. Another command that starts cannot wait for it, nor
        does OK where Fission 180's own draft has nothing to do."""
        if getattr(self, "_ending_for_another", False) or self.formula_error:
            return False
        self._collect()
        if self.limit_searching():
            try:
                self._ok_waits = bool(self._own_drafts(self._spec_options()))
            except Exception:
                self._ok_waits = False
            return self._ok_waits
        self._ok_waits = not self._worked_out(True)
        if self._ok_waits:
            self.limits.note = CLOSING
            self.say("")
        return self._ok_waits

    def _ok_now(self):
        """The OK that waited, once nothing is worked on any more."""
        if not self._ok_waits or self._closed or self._timer.isActive() or self.limit_searching():
            return
        if self._work is not None and not self._work.done:
            return
        self._ok_waits = False
        try:
            self.accept()
        except Exception as exc:
            warn("Draft, OK: %s" % exc)

    def _limit_refuse(self, reason):
        """An angle refused as too steep: held at the steepest one that fits. While OK runs
        the search runs to its end at once (OK takes the held angle and closes in one press:
        review finding DRAFT-1-F1), else in the background (limit_refused_soon)."""
        if self._accepting:
            # a part of a few hundred faces takes a few seconds (one trial draft ~0.3 s)
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                return "again" if self.limit_refused(reason) else None
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return self.limit_refused_soon(reason, self._limit_searched, self._dragging)

    def _dragging(self):
        """True while a handle is being dragged (the mouse moved with a button held within
        the rest time): the background search builds nothing then (a trial draft freezes the
        handle for its whole length, review finding DRAFT-2-F1)."""
        if self._closed or not taskui.button_held():
            return False
        return time.perf_counter() - self.last_moved() < self.PAUSE_MS / 1000.0

    def _note_refusal(self):
        """Remember the picks when they are refused for a reason that does not depend on the
        angle (a face that cannot be drafted, nothing on the pull side of the parting line):
        the live picture is not shown for them (_show_live)."""
        try:
            if self.error and drafting.angle_free(self.error):
                self._refused_for = self._live_key_now()
                self._hide_live()
            else:
                self._refused_for = None
        except Exception:
            self._refused_for = None

    def _native_refusal(self, names):
        """Why FreeCAD's Draft (the step in the document) did not make the draft, in the words
        the limit search knows, or None when it did."""
        if _failed(self.target):
            return drafting.friendly(_status(self.target))
        left = drafting.undrafted(self.base.Shape, self.target.Shape, names)
        if left:
            return (
                trn("{faces} could not be tilted with this plane and angle. Drop it or try "
                "another angle.", "{faces} could not be tilted with this plane and angle. Drop them or try "
                "another angle.", len(left), faces=", ".join(left))
            )
        if drafting.past_point(self.target.Shape) is not None:
            # a round face drafted in past its point: an hourglass OpenCASCADE calls valid
            return drafting.CLOSED
        try:
            with self.as_for_step():
                spec = drafting.build_spec(self.plane_ref, self.options, self.base)
            words = drafting.runaway(
                self.base.Shape,
                self.target.Shape,
                names,
                spec["plane"],
                spec["pull"],
                spec["angle"],
            )
            met = not words and drafting.crosses(self.target.Shape, spec["pull"], spec["angle"])
        except Exception:
            words, met = None, False
        if words:
            return words  # faces far off the pull turned far: a wedge many times the part
        if met:  # walls that have reached each other or another face: Fission 180's own draft joins them
            return drafting.friendly("")
        if not self._sound():
            # FreeCAD's Draft gives a broken solid without a word past what the faces
            # take (OK then refused it silently): the same refusal as Fission 180's own
            # draft, so the angle is held at the steepest one that works
            return drafting.friendly("")
        return None

    def _own_instead(self, names, reason):
        """FreeCAD's Draft refused this draft (`reason`): the step becomes Fission 180's own
        where that builds it (a prism's foot drafted out past the rim of its base: slab by
        slab, as Fusion makes it), as drafting.trial() decides for the limit search, so the
        preview, the search and OK agree. Returns the refusal left (None: built)."""
        try:
            with self.as_for_step():
                drafting.trial(self.base.Shape, self.plane_ref, names, self.options, self.base)
        except drafting.DraftError as exc:
            if "could not be tilted with this plane" in reason:
                return reason  # (it names the faces)
            return str(exc)  # the search's own words for it (a face lying far off the pull)
        new = drafting.update(
            self.target,
            self.base,
            self.plane_ref,
            names,
            self.options,
            self.formula,
            self.formula2,
        )
        if new is not self.target:
            self._looks.restore()
            self._ghost = False
            self.target = new
            self._sync_members()
            self.quiet_recompute()
            self.follow_later()
        if _failed(self.target):
            return drafting.friendly(_status(self.target))
        return None

    def _sound(self):
        """True when FreeCAD's Draft made a sound solid. Checking a part of a few hundred
        faces takes ~0.15 s, so an angle no steeper than one found sound for the same picks
        (on the same side of zero) is taken as sound: a steeper draft is what breaks a part.
        OK checks the solid it keeps in any case."""
        angle = float(self.options.get("angle", 0.0))
        try:
            key = self.limit_key("angle")
        except Exception:
            key = None
        known = self._sound_upto.get(key) if key is not None else None
        if known is not None and 0.0 < angle / known <= 1.0 + 1e-12:
            return True
        if not shape_checks.is_valid(self.target.Shape):
            return False
        if key is not None and (known is None or abs(angle) > abs(known) or angle * known < 0):
            if known is not None and angle * known < 0:
                return True  # the other side of zero: keep the side that was found first
            if len(self._sound_upto) > 16:
                self._sound_upto.clear()
            self._sound_upto[key] = angle
        return True

    def _searching(self, note=SEARCHING):
        """While the steepest angle that fits is looked for (a piece of a build per turn of the event
        loop, so the handle keeps moving), or another way to make the draft is tried: the failed
        preview is not shown, the dialog says what happens (`note`). Returns False (the preview waits)."""
        try:
            self._hide_results()  # the failed solid away, the part before the step see-through
            if self._live is not None:
                self._live.hide()  # an angle that does not work is not shown either
            self.error = None
            self.limits.note = note
            self.say("")
        except Exception as exc:
            warn("Draft: %s" % exc)
        return False

    def _limit_searched(self, limit):
        """The search of the steepest angle that fits ended (the angle is held at it when it
        was still past it): preview now, or once the mouse rests when it is being dragged."""
        try:
            if self._closed:
                return
            if self.limits.note == SEARCHING:
                self.limits.note = ""
            value_limits.busy(self)  # until the preview it asks for has run
            quiet = time.perf_counter() - self.last_moved()
            if quiet < self._rest_needed():
                super().schedule(settle=True)  # (nobody changed anything: an OK that waits goes on)
            else:
                self._timer.stop()
                self._timer.setInterval(0)
                self._timer.start()
        except Exception as exc:
            warn("Draft: %s" % exc)

    def _sync_members(self):
        try:
            followers = modify_bodies.sync(
                self.target,
                [(m.body, self.member_names(m)) for m in self.members],
                modify_bodies.DraftFollower,
                "Draft",
            )
        except modify_bodies.FollowerError as exc:
            self.error = str(exc)
            return
        for member, follower in zip(self.members, followers):
            member.target = follower

    def show_status(self):
        if self.formula_error:
            self.say("⚠ " + self.formula_error)
            return
        if self.base is None:
            self.say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
            return
        if self.error:
            self.say("⚠ " + self.error)
            return
        if self.target is None or self._ready():
            self.say("")
            return
        broken = self.later_broken()
        if broken:
            self.say(tr("⚠ Later steps no longer work: {steps}", steps=", ".join(broken)))
            return
        self.say("")

    def say(self, text):
        """The dialog's message. The note of a angle held at its limit shows under it while
        there is no error."""
        self.message.setText(text)
        limits = getattr(self, "limits", None)
        note = "" if text or limits is None else limits.note
        value_limits.show_note(getattr(self, "limit_label", None), note)
        if limits is not None:
            self.limit_ok_state(text)  # OK greyed while a refusal no angle can cure stays

    # -- the live picture (draft_live.py) ------------------------------------------------------
    def live_shown(self, angle):
        """Called each time the live picture shows a new angle (tests time it)."""

    def _live_key_now(self):
        options = self._spec_options()
        for key in ("angle", "angle2", "formula2"):
            options.pop(key, None)
        plane = (self.plane_ref[0], self.plane_ref[1]) if self.plane_ref else None
        return value_limits.make_key(
            "live",
            self.base.Shape if self.base is not None else None,
            plane,
            list(self.names()),
            [(m.body.Name, m.base.Shape, list(self.member_names(m))) for m in self.members],
            options,
            self._place,
        )

    def _live_overlay(self):
        """The Overlay with pictures of the picks now (made once per set of picks), or None
        when there is nothing to show or it cannot be made."""
        if self._closed or self.base is None or self.plane_ref is None or self._ready():
            return None
        key = self._live_key_now()
        if key == self._live_failed:
            return None
        if self._live is not None and key == self._live_key:
            return self._live
        from . import draft_live

        try:
            options = self._spec_options()
            pictures = []
            with self.as_for_step():
                spec = drafting.build_spec(self.plane_ref, options, self.base)
            placement = self.body.getGlobalPlacement() if self.body else None
            pictures.append(
                draft_live.Picture(self.base.Shape, list(self.names()), spec, placement)
            )
            for member in self.members:
                names = list(self.member_names(member))
                if not names or member.base is None:
                    continue
                with self.as_for_step(member.target):
                    spec = drafting.build_spec(self.plane_ref, options, member.base)
                pictures.append(
                    draft_live.Picture(
                        member.base.Shape, names, spec, member.body.getGlobalPlacement()
                    )
                )
            if self._live is None:
                color, line = _colors(self.base)
                self._live = draft_live.Overlay(Gui.ActiveDocument.ActiveView, color, line)
            self._live.hide()
            self._live.set_pictures(pictures)
            self._live_key = key
            return self._live
        except Exception as exc:
            self._live_failed = key
            self._live_key = None
            if self._live is not None:
                self._live.hide()
            log("Draft: no live picture for these faces (%s); the preview follows on pauses" % exc)
            return None

    def _live_soon(self):
        """Make the picture of new picks while nothing happens, so the first move of the
        handle does not wait for it (it takes up to ~0.2 s on a part of a few hundred faces)."""
        try:
            if self._live is not None and self._live_key == self._live_key_now():
                return
            QtCore.QTimer.singleShot(0, self._prepare_live)
        except Exception:
            pass

    def _prepare_live(self):
        try:
            if not self._closed and not getattr(self.doc, "Recomputing", False):
                self._live_overlay()
        except Exception as exc:
            warn("Draft live picture: %s" % exc)

    def _show_live(self):
        """The drafted faces at the dialog's angle now (a few milliseconds): the preview solid
        is hidden behind the see-through part until the exact one is built."""
        if self._closed or self.formula_error:
            return
        try:
            if self._refused_for is not None and self._refused_for == self._live_key_now():
                self._hide_live()  # refused whatever the angle: the refusal stays in sight
                return
            overlay = self._live_overlay()
            if overlay is None:
                return
            angle = float(self.options.get("angle", 0.0))
            angle2 = float(self.options.get("angle2", angle))
            overlay.show(angle, angle2 if self.options.get("sides") == "two" else None)
            self._hide_results()
            self.live_shown(angle)
        except Exception as exc:
            self._drop_live()
            warn("Draft live picture: %s" % exc)

    def _hide_results(self):
        """The preview solid(s) out of the way of the live picture; the part before the step
        see-through around it (as with the preview)."""
        if self._live_hid:
            return
        targets = [self.target] + [m.target for m in self.members]
        for target in targets:
            if pickpanel.alive(target) and target.ViewObject is not None:
                target.ViewObject.makeTemporaryVisible(False)
        bases = [self.base] + [m.base for m in self.members]
        for base in bases:
            if not pickpanel.alive(base) or base.ViewObject is None:
                continue
            base.ViewObject.makeTemporaryVisible(True)
            if not self._looks.done("ghost:" + base.Name):
                for node in pickpanel.nodes(base.ViewObject.RootNode, "SoMaterial"):
                    if node.getName().getString() == "ShapeMaterial":
                        self._looks.set(node, "transparency", pickpanel.GHOST / 100.0)
        self._live_hid = True

    def _hide_live(self):
        """The live picture away; the preview solid back where it was hidden for it."""
        live = getattr(self, "_live", None)
        if live is not None:
            try:
                live.hide()
            except Exception:
                pass
        if not getattr(self, "_live_hid", False):
            return
        self._live_hid = False
        try:
            if self._ghost:
                for target in [self.target] + [m.target for m in self.members]:
                    if pickpanel.alive(target) and target.ViewObject is not None:
                        target.ViewObject.makeTemporaryVisible(True)
        except Exception as exc:
            warn("Draft preview display: %s" % exc)

    def _drop_live(self):
        self._hide_live()
        self._live = None
        self._live_key = None

    # -- OK / Cancel ------------------------------------------------------------------------
    def accept(self):
        try:
            self._timer.stop()
            if self.base is None:
                self.say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
                return False
            missing = self._ready()
            if missing:
                self.say("⚠ " + missing)
                return False
            if self._ok_in_turns():
                return False
            self._accepting = True
            try:
                if self.limit_searching():  # the search still running: its end now
                    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                    try:
                        self.limit_finish()
                    finally:
                        QtWidgets.QApplication.restoreOverrideCursor()
                self._timer.stop()
                self._preview()  # an angle past what fits is held at the limit here (at once)
            finally:
                self._accepting = False
            obj = self.target
            if self.formula_error or self.error or obj is None:
                self.show_status()
                return False
            state = list(obj.State)
            if "Invalid" in state or "Error" in state or not shape_checks.is_valid(obj.Shape):
                self.show_status()
                return False
            if drafting.past_point(obj.Shape) is not None:  # (the preview refuses it first)
                self.error = drafting.CLOSED
                self.show_status()
                return False
            if any(m.target is None or _failed(m.target) for m in self.members):
                self.show_status()
                return False
            plastic.remember_links(obj, "draft", self.body)  # plastic-1: rule links
            return self.finish_ok()
        except Exception as exc:
            self.say("⚠ %s" % str(exc))
            return False

    def cleanup(self):
        try:
            drafting.BUSY.discard(self.doc.Name)
        except Exception:
            pass
        self._ok_waits = False
        self.limit_cancel()
        self._drop_work()
        value_limits.busy(self, False)
        self._drop_live()
        self._remove_handles()
        self._hide_planes()
        self.value_boxes.discard()
        try:
            drafting.forget()  # (the shapes the previews kept: the step is already built)
        except Exception as exc:
            warn("draft: %s" % exc)
        super().cleanup()


def _colors(base):
    """(face colour, edge colour) of the part, for the live picture."""
    face, line = (0.8, 0.8, 0.8), (0.1, 0.1, 0.1)
    try:
        vobj = base.ViewObject
        try:
            face = tuple(vobj.ShapeAppearance[0].DiffuseColor[:3])
        except Exception:
            face = tuple(vobj.ShapeColor[:3])
        line = tuple(vobj.LineColor[:3])
    except Exception:
        pass
    return face, line


def _failed(obj):
    try:
        state = list(obj.State)
    except Exception:
        return False
    return "Invalid" in state or "Error" in state


def _status(obj):
    """FreeCAD's error text of a failed step ('' when it gives none: Draft often does)."""
    try:
        from . import failed_steps

        return failed_steps.why(obj) or ""
    except Exception:
        return ""


# -- command -----------------------------------------------------------------------------
class DraftCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Draft"),
            "ToolTip": tr("Tilt faces so a mould can be pulled off: pick the pull direction (and a "
            "parting line), then the faces, drag or type the angle, with a live preview"),
            "Pixmap": ui_icon_path("draft"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start()
        except Exception as exc:
            warn("Draft could not start: %s" % exc)


def start():
    """Run Draft: a plane / faces selected beforehand are taken at once; with nothing
    selected the dialog opens and waits for the pull direction."""
    selection = pickpanel.capture_selection()
    picked_body = pickpanel.selected_body()
    if not commands.finish_open_dialog():
        return None
    doc = App.ActiveDocument
    if doc is None:
        return None
    from . import shell_ui

    body, base = shell_ui.start_body(picked_body)
    if base is None:
        commands.tell(tr("Draft needs a solid: make one first (Create Sketch, then Extrude)."))
        return None
    pickpanel.activate(body)
    pickpanel.reselect(selection)
    picks = [(obj, short) for obj, short, _p in pickpanel.selection_entries(doc)]
    panel = None
    try:
        panel = DraftPanel(doc, picks=picks, body=body)
        Gui.Control.showDialog(panel)
    except Exception:
        if panel is not None and not panel._closed:
            try:
                panel.reject()
            except Exception:
                pass
        raise
    log("draft started with %d pick(s)" % len(picks))
    return panel


def edit_draft(obj):
    """Timeline double-click: the Draft dialog on the existing draft."""
    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(DraftPanel(obj.Document, feature=obj))
    except Exception as exc:
        warn("could not edit %s: %s" % (obj.Label, exc))


COMMANDS = {"Fission180_Draft": DraftCommand}
EDITORS = {drafting.NATIVE: edit_draft, "Fission180::" + drafting.KIND: edit_draft}
