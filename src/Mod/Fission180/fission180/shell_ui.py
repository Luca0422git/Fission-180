# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell with Fusion's dialog.

Pressing Shell with nothing selected opens the dialog, which waits for a pick:
  * click faces of the part to take them away (click a picked one again to drop it);
    Tangent Chain also takes the faces that continue a picked face smoothly;
  * pick the body itself (click it in the browser, or have it selected before pressing
    Shell) to make it hollow, a closed wall all round;
  * faces (or the body) selected before pressing Shell are taken at once.
Inside Thickness / Outside Thickness with Direction Inside, Outside or Both, Shell Type
Sharp or Rounded (how walls meet outside the part). The blue arrows on the opening's rim
drag the thicknesses. The result is previewed solid inside the see-through part. A wall
dragged or typed thicker than fits stops at the thickest one that works and the dialog says
so (Luca, 2026-10-21; Fusion refuses it: value_limits.py); a wall from a formula that does
not fit is explained (with the thickest one that does) and OK waits for a fix. Fields take
parameters and formulas ("wall", "wall * 2").

Built on FreeCAD's PartDesign::Thickness, or Fission 180's ShellFeature for what that cannot
do (hollow body, Both): see shelling.py. Double-click the step in the timeline to edit.
"""

import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, drag_snap, hole_common, live_shapes, log, modify_bodies, pickpanel, preview
from . import design_units
from . import shape_id, shelling, tries_outside
from . import ui_icon_path, value_limits, warn
from . import plastic  # plastic rule defaults (plastic-1)
from .compat import QtWidgets
from .taskui import DistanceField, ValueBoxes
from .i18n import known_text, tfmt, tjoin, tr, trn

PICK_HELP = (
    tr("Click faces to take away (click one again to drop it).\n"
    "Pick the body in the browser to make it hollow.")
)
ARROW_LENGTH = 2.2  # the arrow's length in units of the handle size (ball, shaft, head)
DIRECTION_ITEMS = [(tr("Inside"), "inside"), (tr("Outside"), "outside"), (tr("Both"), "both")]
TYPE_ITEMS = [
    (tr("Sharp"), "sharp", True, tr("Walls meet in sharp corners outside the part")),
    (tr("Rounded"), "rounded", True, tr("Walls meet in rounded corners outside the part")),
]


class ViewProviderShell:
    """View provider of Fission 180's shell feature (hollow body / Both)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("shell")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        edit_shell(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        edit_shell(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def start_body(preferred=None):
    """(body, base) a new shell works on: the preferred/active body if it has a solid,
    else the first body of the design that has one."""
    doc = App.ActiveDocument
    if doc is None:
        return None, None
    candidates = []
    for body in (preferred, commands.find_body()):
        if body is not None and body not in candidates:
            candidates.append(body)
    # (not a body a Combine used up: it is not in the design)
    candidates += [b for b in bodies.present_bodies(doc) if b not in candidates]
    for body in candidates:
        base = shelling.solid_base(body)
        if base is not None:
            return body, base
    return (candidates[0] if candidates else None), None


TRYING = tr("Trying this wall…")


class ShellPanel(pickpanel.PickPanel, value_limits.LimitedValues, live_shapes.LivePanel):
    title = tr("Shell")
    icon = "shell"
    # While a wall arrow is dragged the walls follow it as a picture (live_shapes) and the
    # exact shell is built once the mouse rests or is let go (taskui.Panel.schedule(settle))
    LIVE_NAME = "Shell live picture"  # no-tr (the log)
    last = None  # the most recent panel (tests and diagnostics)

    def __init__(self, doc, feature=None, picks=None, body=None):
        super().__init__(doc, tr("Shell") if feature is None else tr("Edit Shell"))
        ShellPanel.last = self
        self.target = feature
        self.editing = feature is not None
        self.picked = []  # faces the user clicked, on self.base
        self.whole = False  # the body itself is picked: it becomes hollow
        walls = ("inside", "outside")
        self.options = design_units.start_values(shelling.default_options(), walls, doc)
        self.formulas = {"inside": "", "outside": ""}
        self.formula_errors = {}
        self.snap = None  # drag_snap.DragSnap of the arrows
        self.arrows = []  # (pickpanel.Arrow, spot, origin, direction) in global coordinates
        self.value_boxes = ValueBoxes(self, default="inside#0")  # the box next to each arrow
        self._chains = {}
        self._why = None  # value_limits.Heard: walls a program beside this one works on, ...
        self._heard = None  # ... the last ones it answered for
        self._refused = False  # the walls tried last were
        self._made = None  # (options, formulas) of the step shown now
        self.limit_init()  # a wall past what fits stops at the thickest that works
        if feature is not None:
            self.body = shelling.owner_body(feature)
            base, names, options, formulas = shelling.read(feature)
            self.base = base
            self.picked = list(names)
            self.whole = not names
            self.options.update(options)
            self.formulas.update({k: v for k, v in formulas.items() if v})
            for follower in modify_bodies.followers_of(feature):  # the other bodies (Fusion)
                member = self.add_member(bodies.body_of(follower), follower.BaseFeature)
                link = follower.Faces
                member.picked = [s.lstrip("?") for s in (link[1] if link else []) if s]
                member.whole = not member.picked
                member.target = follower
        else:
            self.body, self.base = start_body(body)
            # plastic-1: a component with a plastic rule shells with its wall
            plastic.apply_defaults(self.options, self.body, "shell")
        self._build()
        self.finish_layout()
        self.limit_label = value_limits.note_label()  # "Largest that fits here: ..."
        self.layout.addRow(self.limit_label)
        try:
            self._start(picks or [])
        except Exception as exc:  # never leave a half-open dialog without a reason
            self.say("⚠ %s" % str(exc))
            warn("Shell could not start picking: %s" % exc)

    # -- layout -------------------------------------------------------------------------
    def _build(self):
        self.selection = hole_common.SelectionField(self, "faces", tr("Select"))
        self.selection.set_active(True)
        self.selection.button.setToolTip(PICK_HELP)
        self.layout.addRow(tr("Faces/Body"), self.selection.widget)
        self.help = QtWidgets.QLabel(PICK_HELP)
        self.help.setWordWrap(True)
        self.help.setStyleSheet("color: #9aa4b1;")
        self.layout.addRow(self.help)
        self.tangent = QtWidgets.QCheckBox()
        self.tangent.setChecked(bool(self.options.get("tangent", True)))
        self.tangent.setToolTip(tr("Also take away the faces that continue a picked face smoothly"))
        self.tangent.toggled.connect(self._tangent_toggled)
        self.layout.addRow(tr("Tangent Chain"), self.tangent)
        self.inside = DistanceField(self.options["inside"], on_change=self._inside_typed)
        self.inside.widget.setProperty("minimum", 0.0)
        self.inside_label = QtWidgets.QLabel(tr("Inside Thickness"))
        self.layout.addRow(self.inside_label, self.inside.widget)
        self.outside = DistanceField(self.options["outside"], on_change=self._outside_typed)
        self.outside.widget.setProperty("minimum", 0.0)
        self.outside_label = QtWidgets.QLabel(tr("Outside Thickness"))
        self.layout.addRow(self.outside_label, self.outside.widget)
        self.direction = pickpanel.combo(DIRECTION_ITEMS, self.options["direction"])
        self.direction.currentIndexChanged.connect(self._direction_changed)
        self.layout.addRow(tr("Direction"), self.direction)
        self.shell_type = pickpanel.combo(TYPE_ITEMS, self.options["shell_type"])
        self.shell_type.currentIndexChanged.connect(self._type_changed)
        self.layout.addRow(tr("Shell Type"), self.shell_type)
        self.formula_label = QtWidgets.QLabel("")
        self.formula_label.setWordWrap(True)
        self.formula_label.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(self.formula_label)
        # Fusion's fields take parameters and formulas; FreeCAD's number field does not.
        self._formula_inputs = [
            preview.FormulaInput(self, "inside", self.inside),
            preview.FormulaInput(self, "outside", self.outside),
        ]
        self._rows()
        self._show_formulas()

    def _rows(self):
        direction = self.direction.currentData()
        for widget in (self.inside.widget, self.inside_label):
            widget.setVisible(direction in ("inside", "both"))
        for widget in (self.outside.widget, self.outside_label):
            widget.setVisible(direction in ("outside", "both"))

    # -- starting -----------------------------------------------------------------------
    def _start(self, picks):
        if self.base is None:
            self.say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
            return
        for obj, short in picks:
            if not short and obj.TypeId == "PartDesign::Body":
                self._pick_body(obj)
            elif short.startswith("Face"):
                self._add_face(obj, short)
        self.remember_later(self.target if self.editing else self.base)
        self.start_picking()
        self._picks_updated(schedule=False)
        if self.target is not None:
            self.show_preview(True)
        if self.has_picks():
            self.schedule()

    # -- the picks (PickPanel calls these) ---------------------------------------------------
    def has_picks(self):
        return self.whole or bool(self.picked)

    def chain(self, name):
        if not self.tangent.isChecked() or self.base is None:
            return [name]
        if name not in self._chains:
            try:
                self._chains[name] = shelling.tangent_faces(self.base.Shape, [name])
            except Exception:
                self._chains[name] = [name]
        return self._chains[name]

    def _all_taken(self, names):
        """A refusal of its own when Tangent Chain took every face of the body (a finished form runs on
        smoothly all round): nothing is left to be a wall, whatever the thickness."""
        try:
            if self.whole or len(names) < len(self.base.Shape.Faces) or len(self.picked) == len(names):
                return ""
            return (
                tr("Tangent Chain takes every face of this body away, since they all run on smoothly from "
                "the one you clicked. Turn Tangent Chain off to take away only that one.")
            )
        except Exception:
            return ""

    def _with_chain_note(self, said, names):
        note = self._chain_note(names)
        return tjoin(" ", [said, note]) if note else said

    def _chain_note(self, names):
        """What to add to a refusal when Tangent Chain took faces that were not clicked: on
        a part with rounded edges it runs on over the rounds to the side walls beyond them
        (a box with rounded top edges: the top, the rounds and all four sides), which a
        beginner does not expect and no thinner wall cures."""
        try:
            if not self.tangent.isChecked() or self.whole:
                return ""
            extra = len(names) - len(self.picked)
            if extra <= 0:
                return ""
            return (
                trn("Tangent Chain also takes away the {n} face that continues the picked face "
                "smoothly (rounds, and the sides beyond them): turn Tangent Chain off to take "
                "away only the face you clicked.", "Tangent Chain also takes away the {n} faces that continue the picked face "
                "smoothly (rounds, and the sides beyond them): turn Tangent Chain off to take "
                "away only the face you clicked.", extra)
            )
        except Exception:
            return ""

    def _little_left(self):
        """Said with a shell that is made: Tangent Chain took more faces than are left to be walls (_chain_note: of a
        box with rounded top edges only the floor stays), which looks like a mistake of the program."""
        try:
            names = self.names()
            if 2 * len(names) <= len(self.base.Shape.Faces):
                return ""
            return self._chain_note(names).strip()
        except Exception:
            return ""

    def names(self):
        """The faces taken away: the picks with their tangent chains."""
        if self.whole:
            return []
        found = []
        for pick in self.picked:
            for name in self.chain(pick):
                if name not in found:
                    found.append(name)
        return found

    def shown(self):
        names = self.names()
        entries = [(self.base, names)] if names and self.base is not None else []
        for member in self.members:
            member_names = self.member_names(member)
            if member_names and member.base is not None:
                entries.append((member.base, member_names))
        return entries

    # -- other bodies (Fusion's Shell takes faces or bodies of several bodies) ----------------
    def member_chain(self, member, name):
        if not self.tangent.isChecked():
            return [name]
        if name not in member.chains:
            try:
                member.chains[name] = shelling.tangent_faces(member.base.Shape, [name])
            except Exception:
                member.chains[name] = [name]
        return member.chains[name]

    def member_names(self, member):
        if member.whole:
            return []
        found = []
        for pick in member.picked:
            for name in self.member_chain(member, pick):
                if name not in found:
                    found.append(name)
        return found

    def _joinable(self, obj):
        """(body, base) of another body `obj` (or a face's step) belongs to, when the dialog
        already has picks: it joins the same Shell step (Fusion)."""
        if not self.has_picks() and not self.members:
            return None
        body = obj if obj.TypeId == "PartDesign::Body" else shelling.owner_body(obj)
        if body is None or body is self.body:
            return None
        member = self.member(body)
        if member is not None:
            return body, member.base
        base = modify_bodies.base_for(self.target, body)
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            return None
        return body, base

    def _other_body_solid(self, obj):
        """(body, base) when `obj` belongs to another body with a solid, and the dialog may
        still move there (nothing picked yet, not editing)."""
        if self.editing or self.has_picks() or self.members:
            return None
        body = obj if obj.TypeId == "PartDesign::Body" else shelling.owner_body(obj)
        if body is None or body is self.body:
            return None
        base = shelling.solid_base(body)
        if base is None:
            return None
        return body, base

    def allow(self, obj, short):
        if self.base is None or obj is None:
            return False
        if not short:
            return obj.TypeId == "PartDesign::Body" and (
                obj is self.body
                or self._other_body_solid(obj) is not None
                or self._joinable(obj) is not None
            )
        if not short.startswith("Face"):
            return False
        if obj.Name == self.base.Name:
            return True
        if self.member_of_object(obj) is not None:
            return True
        if shelling.owner_body(obj) is self.body:
            return False  # an older step of this body (a click in the timeline roll-back)
        follow = self._other_body_solid(obj)
        if follow is not None:
            return obj is follow[1]
        join = self._joinable(obj)
        return join is not None and obj is join[1]

    def picks_changed(self, added, dropped):
        changed = False
        for obj, short, _point in dropped:
            if short.startswith("Face") and obj is self.base:
                changed = self._drop(short) or changed
            elif short.startswith("Face") and self.member_of_object(obj) is not None:
                changed = self._drop_member_face(self.member_of_object(obj), short) or changed
        for obj, short, _point in added:
            if not short:
                if obj.TypeId == "PartDesign::Body":
                    changed = self._pick_body(obj) or changed
            elif short.startswith("Face"):
                changed = self._add_face(obj, short) or changed
        if changed:
            self._picks_updated(schedule=False)
        return changed

    def _add_face(self, obj, short):
        if self.base is None:
            return False
        member = self.member_of_object(obj)
        if obj is not self.base and member is None:
            follow = self._other_body_solid(obj)
            join = self._joinable(obj) if follow is None else None
            if follow is not None:
                self.switch_body(*follow)
                pickpanel.activate(follow[0])
                self._chains = {}
            elif join is not None:
                member = self.add_member(*join)
                return self._add_member_face(member, obj, short)
            name = pickpanel.match_face(self.base, obj, short)
        elif member is not None:
            return self._add_member_face(member, obj, short)
        else:
            name = short
        if not name or not shelling.removable(self.base.Shape, name):
            self.help.setText(tr("That face is not on {body}; click a face of it.", body=self.body.Label))
            return False
        self.whole = False
        if name in self.picked or name in self.names():
            return False
        self.picked.append(name)
        return True

    def _add_member_face(self, member, obj, short):
        name = pickpanel.match_face(member.base, obj, short) if obj is not member.base else short
        if not name or not shelling.removable(member.base.Shape, name):
            return False
        member.whole = False
        if name in member.picked or name in self.member_names(member):
            return False
        member.picked.append(name)
        return True

    def _drop_member_face(self, member, name):
        before = len(member.picked)
        member.picked = [p for p in member.picked if name not in self.member_chain(member, p)]
        if not member.picked and not member.whole:
            self.drop_member(member.body)
        return len(member.picked) != before

    def _drop(self, name):
        before = len(self.picked)
        self.picked = [p for p in self.picked if name not in self.chain(p)]
        return len(self.picked) != before

    def _pick_body(self, obj):
        if obj is not self.body:
            member = self.member(obj)
            if member is not None:  # a picked body clicked again in the browser: dropped
                self.drop_member(obj)
                return True
            join = self._joinable(obj)
            if join is not None:
                member = self.add_member(*join)
                member.whole = True
                member.picked = []
                return True
            follow = self._other_body_solid(obj)
            if follow is None:
                self.help.setText(tr("This shell belongs to {body}.", body=self.body.Label))
                return False
            self.switch_body(*follow)
            pickpanel.activate(follow[0])
            self._chains = {}
        if self.whole:
            return False
        self.whole = True
        self.picked = []
        return True

    def activate(self, name):
        self.selection.set_active(True)

    def clear_field(self, name):
        if self.has_picks() or self.members:
            self.picked = []
            self.whole = False
            for member in list(self.members):
                self.drop_member(member.body)
            self._sync()
            self._picks_updated()

    def _picks_updated(self, schedule=True):
        self.limits.note = ""  # a limit found for the old picks no longer applies
        if self.whole:
            text = tr("Body")
        else:
            count = len(self.names())
            text = trn("{n} face", "{n} faces", count) if count else ""
        if self.members:
            text = trn(
                "{picked} + {n} other body",
                "{picked} + {n} other bodies",
                len(self.members),
                picked=text or trn("{n} face", "{n} faces", 0),
            )
        self.selection.set_text(text)
        if self.whole:
            self.help.setText(tr("The body becomes hollow. Click a face to take it away instead."))
        elif not self.picked:
            self.help.setText(PICK_HELP)
        else:
            self.help.setText(
                tr("Click more faces to take away (also of other bodies), or a picked one to "
                "drop it.")
            )
        self._update_arrows()
        if schedule:
            self.schedule()

    def _tangent_toggled(self, *_):
        self.options["tangent"] = self.tangent.isChecked()
        self._chains = {}
        self._sync()
        self._picks_updated()

    # -- values -----------------------------------------------------------------------------
    def _inside_typed(self, value):
        self._typed("inside", value)

    def _outside_typed(self, value):
        self._typed("outside", value)

    def _typed(self, what, value):
        field = self.inside if what == "inside" else self.outside
        source = "formula" if self.formulas.get(what) else "typed"
        held = self.limit_edit(what, value, source)
        held_again = held != value
        if held_again:
            value_limits.show_held(self.limit_shower, what, field, value, held)
            value = held
        there = held_again and self._made == (dict(self.options), dict(self.formulas)) and not self.error
        self.options[what] = value
        found = False
        for dragger, spot, _origin, _direction in self.arrows:
            if spot["what"] == what:
                dragger.set_distance(max(value, 0.0))
                found = True
        if not found and self.has_picks():
            self._update_arrows()  # the arrow comes back with a value it can show
        if there and self._made[0] == self.options and not self._timer.isActive():
            self.limit_good()
            self.show_status()  # held at its limit once more: these walls are there
            return
        self.schedule()

    def _make_snap(self):
        """The arrows snap to what the mouse is over (drag_snap): a wall that ends level with
        a corner, an edge, a parallel face or a sketch point. An arrow stands a little off the
        rim (its drawing), across the way it measures, so its foot gives the wall."""
        from . import extrude

        mine = [self.body] + [m.body for m in self.members]
        shape = extrude._to_global(self.base.Shape, self.base).copy()
        self.snap = drag_snap.DragSnap(
            own=lambda obj: extrude.owner_body(obj) in mine and not extrude.is_sketch(obj),
            base=lambda: shape,
            allow=lambda value: value >= 0.01,  # (a wall too thick is held, in _dragged)
        )

    def _drop_snap(self):
        snap, self.snap = self.snap, None
        if snap is not None:
            snap.remove()

    def _held_arrow(self, what):
        """The arrow of `what` being dragged (two may show one thickness)."""
        mine = [a for a, spot, _o, _d in self.arrows if spot["what"] == what]
        return next((a for a in mine if a.dragging()), mine[0] if mine else None)

    def _dragged(self, what, distance, released=False):
        arrow = self._held_arrow(what)
        found = None
        if self.snap is not None and arrow is not None:
            found = self.snap.at(arrow, distance, released)
        value = (
            found[0] if found is not None else max(0.01, design_units.dragged(distance, self.doc))
        )
        if found is not None and not released:
            self._arrow_to(what, value)
        held = self.limit_edit(what, value, "dragged")
        if held != value:
            value = held
            self._arrow_to(what, value)  # the arrow stops at the thickest wall that fits
        elif released and abs(value - distance) > 1e-9:
            # dragged through the surface: the arrow goes back to the thinnest wall
            for dragger, spot, _origin, _direction in self.arrows:
                if spot["what"] == what:
                    dragger.set_distance(value)
        changed = abs(float(self.options.get(what, -1.0)) - value) > 1e-12
        self.options[what] = value
        field = self.inside if what == "inside" else self.outside
        field.set_value(value)
        if self.formulas.get(what):
            self.formulas[what] = ""  # a drag gives a plain number
            self._show_formulas()
            changed = True
        if changed:
            self.schedule(settle=self.live_show())  # with a picture: the shell at the rest
        elif self.limits.note and not self.error:
            self.show_status()  # held at the limit: nothing to rebuild

    # -- the live picture (live_shapes.ShellPicture) ---------------------------------------------
    def live_key(self):
        if self.base is None or self.formula_errors or not self.has_picks():
            return None
        return value_limits.make_key(
            "shell-live",
            self.base.Shape,
            list(self.names()),
            bool(self.whole),
            self.options.get("direction"),
            [(m.body.Name, m.base.Shape, list(self.member_names(m))) for m in self.members],
        )

    def live_make(self):
        direction = self.options.get("direction", "inside")
        pictures = [
            live_shapes.ShellPicture(
                self.base.Shape, list(self.names()), direction, self._placement(self.body)
            )
        ]
        for member in self.members:
            if member.base is None:
                continue
            pictures.append(
                live_shapes.ShellPicture(
                    member.base.Shape,
                    list(self.member_names(member)),
                    direction,
                    self._placement(member.body),
                )
            )
        return pictures

    @staticmethod
    def _placement(body):
        return body.getGlobalPlacement() if body is not None else None

    def live_values(self):
        return {
            "inside": float(self.options.get("inside", 0.0)),
            "outside": float(self.options.get("outside", 0.0)),
        }

    def live_hide_objects(self):
        return [self.target] + [m.target for m in self.members]

    def live_ghost_objects(self):
        return [self.base] + [m.base for m in self.members]

    def live_colors(self):
        return live_shapes.colors(self.base)

    def live_looks(self):
        return self._looks  # the dialog's own: its preview ghosts the part the same way

    def _arrow_to(self, what, value):
        for dragger, spot, _origin, _direction in self.arrows:
            if spot["what"] == what:
                try:
                    dragger.set_distance(value)
                except Exception:
                    pass

    # -- walls past what fits (value_limits.LimitedValues) ---------------------------------------
    def limit_key(self, what):
        options = {k: v for k, v in self.options.items() if k != what}
        return value_limits.make_key(
            "shell",
            self.base.Shape if self.base is not None else None,
            self.names(),
            self.whole,
            [(m.body.Name, self.member_names(m)) for m in self.members],
            options,
            what,
        )

    def limit_works(self, what):
        options = dict(self.options)
        shape, names = self.base.Shape, list(self.names())
        members = [(m.base.Shape, list(self.member_names(m))) for m in self.members]

        def works(value):
            trial = dict(options)
            trial[what] = value
            # (only whether it fits: the refusals' words are not shown during the search)
            shelling.trial(shape, names, trial, explain=False)
            for member_shape, member_names in members:
                shelling.trial(member_shape, member_names, trial, explain=False)
            return True

        return works

    def limit_outside(self, what):
        options = dict(self.options)
        parts = [(self.base.Shape, list(self.names()))]
        parts += [(m.base.Shape, list(self.member_names(m))) for m in self.members]
        allowed = []

        def asked(value):
            if not allowed:
                allowed.append(all(shelling.asked_outside(shape, names, options) for shape, names in parts))
            if not allowed[0]:
                return None
            shapes, picks = [shape for shape, _names in parts], [names for _shape, names in parts]
            return "fission180.shelling", "fits", shapes, [picks, dict(options, **{what: value})]

        return asked

    def limit_value(self, what):
        return float(self.options.get(what, 0.0))

    def limit_name(self, what):
        """What the note calls a wall held when it names it (both held at once)."""
        return tr("Inside Thickness") if what == "inside" else tr("Outside Thickness")

    def limit_in_use(self, what):
        """A wall counts only when the Direction makes it (Both: both)."""
        direction = self.options.get("direction", "inside")
        return direction == "both" or direction == what

    def limit_set(self, what, value):
        self.options[what] = value
        field = self.inside if what == "inside" else self.outside
        value_limits.show_held(self.limit_shower, what, field, field.value(), value)
        self._arrow_to(what, value)

    def limit_keep(self):
        return self.base.Shape if self.base is not None else None

    def _direction_changed(self, *_):
        self.options["direction"] = self.direction.currentData()
        self._rows()
        self._update_arrows()
        self.schedule()

    def _type_changed(self, *_):
        self.options["shell_type"] = self.shell_type.currentData()
        self.schedule()

    def _collect(self):
        self.options["direction"] = self.direction.currentData()
        self.options["shell_type"] = self.shell_type.currentData()
        self.options["tangent"] = self.tangent.isChecked()
        if not self.formulas.get("inside"):
            self.options["inside"] = self.limit_held("inside", self.inside.value())
        if not self.formulas.get("outside"):
            self.options["outside"] = self.limit_held("outside", self.outside.value())

    # -- formulas (preview.FormulaInput calls these) -------------------------------------------
    def formula_typed(self, key, text, value):
        self.formula_errors.pop(key, None)
        self.formulas[key] = text
        self.options[key] = value
        self._show_formulas()
        self._typed(key, value)

    def formula_cleared(self, key):
        self.formula_errors.pop(key, None)
        if self.formulas.get(key):
            self.formulas[key] = ""
            self._show_formulas()
        field = self.inside if key == "inside" else self.outside
        self._typed(key, field.value())

    def formula_failed(self, key, text):
        self.formula_errors[key] = text
        self.show_status()

    def _show_formulas(self):
        lines = []
        for key, label in (("inside", tr("Inside Thickness")), ("outside", tr("Outside Thickness"))):
            if self.formulas.get(key):
                lines.append(tfmt("{name} = {formula}", name=label, formula=self.formulas[key]))
        self.formula_label.setText(tjoin("\n", lines))

    # -- arrows ---------------------------------------------------------------------------
    def _remove_arrows(self):
        for dragger, _spot, _origin, _direction in self.arrows:
            dragger.remove()
        self.arrows = []

    def _update_arrows(self):
        self._remove_arrows()
        if self.base is None or self._closed or not self.has_picks():
            return
        try:
            self._collect()
            view = Gui.ActiveDocument.ActiveView
            toward = -view.getViewDirection()
            placement = self.body.getGlobalPlacement() if self.body else App.Placement()
            local_toward = placement.Rotation.inverted().multVec(toward)
            shape = self.base.Shape
            spots = shelling.arrow_spots(shape, self.names(), self.options, local_toward)
            size = max(2.0, min(shape.BoundBox.DiagonalLength * 0.06, 12.0))
            self._drop_snap()
            self._make_snap()
            for spot in spots:
                # the ball sits where the wall ends (rim + thickness), the arrow beyond it
                local = spot["point"] + spot["lift"] * (0.25 * size)
                origin = placement.multVec(local)
                direction = placement.Rotation.multVec(spot["direction"])
                value = float(self.options.get(spot["what"], 1.0))
                dragger = pickpanel.Arrow(
                    origin,
                    direction,
                    value,
                    size * ARROW_LENGTH,
                    on_drag=lambda d, w=spot["what"]: self._dragged(w, d),
                    on_release=lambda d, w=spot["what"]: self._dragged(w, d, True),
                )
                self.arrows.append((dragger, spot, origin, direction))
                self._attach_box(dragger, spot["what"], len(self.arrows) - 1)
        except Exception as exc:
            warn("Shell arrow unavailable: %s" % exc)

    def _attach_box(self, dragger, what, index):
        """The value box next to an arrow: the thickness field's text (inside or outside),
        and a value or formula typed in it goes to that field."""
        field = self.inside if what == "inside" else self.outside
        return self.value_boxes.attach(
            dragger,
            "%s#%d" % (what, index),
            lambda: field.widget.text(),
            lambda text: self._box_typed(what, text),
        )

    def _box_typed(self, what, text):
        if self._closed:
            return
        for formula in self._formula_inputs:
            if formula.key == what:
                formula.take(text)
                return

    # -- preview --------------------------------------------------------------------------
    def _preview(self):
        """The exact shell; the live picture goes (the exact one is there, or refused)."""
        if self.limit_waits():
            return  # the search of the thickest wall that fits previews when it ends
        try:
            self._preview_exact()
        finally:
            self.live_hide()
            if not self._closed:
                self.live_soon()

    def _preview_exact(self):
        if self._closed or self.base is None:
            return
        self._collect()
        if self.formula_errors:
            self.show_status()
            return
        names = self.names()
        if not names and not self.whole:
            self.error = None
            if self.target is not None and not self.editing:
                target, self.target = self.target, None
                self._made = None
                self._looks.restore()
                self._ghost = False
                shelling.remove(target)
                self.quiet_recompute()  # the body's shape is the step before again
                self.prepare_display()
            self.show_preview(False)
            self.show_status()
            return
        try:
            if not self._tried(names):
                return  # previews again when the reason is known
        except shelling.ShellError as exc:
            held = self.limit_refuse(str(exc))
            if held == "again":
                self._preview_exact()  # held at the thickest wall that fits: preview that
                return
            if held == "later":
                return  # looked for one trial per event-loop turn; previews when found
            self.error = self._all_taken(names) or self._with_chain_note(str(exc), names)
            self.show_status()
            self._hint.start()
            return
        self.error = self._made = None
        self.limit_good()
        if self.target is None:
            self.target = shelling.make(
                self.body, self.base, names, self.options, formulas=self.formulas
            )
        else:
            new = shelling.update(self.target, self.base, names, self.options, self.formulas)
            if new is not self.target:
                self._looks.restore()  # the old preview's look; the new one gets its own
                self._ghost = False
                self.target = new
        self._sync_members()
        self.quiet_recompute()
        self._made = (dict(self.options), dict(self.formulas))
        self.follow_later()
        self.show_preview(True)
        self.show_status()

    def _tried(self, names):
        """The walls built once, the design as it was: True, or ShellError with the reason. False: a program beside this
        one works on it (_ask_beside), and it previews again then. That is where one wall of this part takes long: the
        reason of a refusal (up to two more tries), and a wall typed after one that was refused."""
        label, shape, picks = "", self.base.Shape, names
        if self._refused and not self._limit_held_lines and not self.members:  # (a wall held at its limit fits)
            if self._ask_beside("looked_into", shape, picks):
                return False
        worked = time.thread_time()
        try:
            shelling.trial(shape, picks, self.options, explain=False)
            for member in self.members:
                label = "%s: " % member.body.Label
                shape, picks = member.base.Shape, self.member_names(member)
                shelling.trial(shape, picks, self.options, explain=False)
            self._refused = False
            return True
        except shelling.ShellError:
            self._refused = True
        finally:
            if time.thread_time() - worked > value_limits.SLOW_S:
                self.limit_slow = True
                tries_outside.warm()  # (it is there when a value is looked for)
        if self._ask_beside("look_into", shape, picks):
            return False
        try:
            shelling.trial(shape, picks, self.options)
        except shelling.ShellError as exc:
            raise shelling.ShellError(label + str(exc)) if label else exc
        return True

    def _ask_beside(self, function, shape, picks):
        """True while the program beside this one works on `function` of shelling for these walls."""
        options, picks = dict(self.options), list(picks)
        key = (shape_id.of(shape), tuple(picks), tuple(sorted(options.items())))
        if self._why is not None and not self._why.done and self._why.key == key and not self._ends():
            return True
        self._drop_why()
        if not self.limit_slow or self._ends() or key == self._heard:
            return False
        if shelling.answer_known(shape, picks, options, function == "look_into"):
            return False
        if not shelling.asked_outside(shape, picks, options):
            return False
        more = [shelling.refusal(shape, picks, options)] if function == "look_into" else []
        question = tries_outside.ask("fission180.shelling", function, [shape], [[picks], options] + more)
        if question is None:
            return False

        def heard(answer):
            self._why = None
            self._heard = key  # (what it could not say is worked out here)
            if answer.fits is False:
                shelling.reason_heard(shape, picks, options, answer.why)
            if self.limits.note == TRYING:
                self.limits.note = ""
            self._preview()

        self._why = value_limits.Heard(question, heard, key)
        self.limit_said(TRYING)
        return True

    def _ends(self):
        return getattr(self, "_limit_accepting", False)  # (OK waits for nobody)

    def _drop_why(self):
        """Nobody waits for the walls worked on beside this program."""
        why, self._why = self._why, None
        if why is not None:
            why.cancel()

    def _sync_members(self):
        """The other bodies' follower steps match the members (made, updated, removed)."""
        try:
            followers = modify_bodies.sync(
                self.target,
                [(m.body, self.member_names(m)) for m in self.members],
                modify_bodies.ShellFollower,
                "Shell",
            )
        except modify_bodies.FollowerError as exc:
            self.error = str(exc)
            return
        for member, follower in zip(self.members, followers):
            member.target = follower

    def _compute_hint(self):
        """A wall from a formula that does not fit (it is not held at the limit): the error
        also says the thickest wall that fits."""
        try:
            if self._closed or not self.error or self.base is None:
                return

            def say(text):
                if self.error and text != self.error and not self._closed:
                    self.say("⚠ " + text)

            self.limit_hint_soon(self.error, say)
        except Exception as exc:
            warn("Shell thickness hint: %s" % exc)

    def show_status(self):
        if self.formula_errors:
            self.say("⚠ " + list(self.formula_errors.values())[0])
            return
        if self.base is None:
            self.say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
            return
        if self.error:
            self.say("⚠ " + self.error)
            return
        obj = self.target
        if obj is None or not self.has_picks():
            self.say("")
            return
        text = preview.failure(obj)
        if text:
            self.say("⚠ " + shelling.friendly(text))
            return
        for member in self.members:
            text = preview.failure(member.target) if member.target is not None else ""
            if text:
                self.say(tfmt("⚠ {body}: {error}", body=member.body.Label, error=shelling.friendly(text)))
                return
        broken = self.later_broken()
        if broken:
            self.say(tr("⚠ Later steps no longer work: {steps}", steps=", ".join(broken)))
            return
        words = ""
        if self.snap is not None:
            for what in ("inside", "outside"):
                words = words or self.snap.words(self.options.get(what, -1.0))
        self.say("")
        words = words or known_text(getattr(obj, "Fission180Warning", ""))  # (a form's wall, not quite even)
        words = words or self._little_left()
        if words:
            self.message.setText(words)

    def say(self, text):
        """The dialog's message. The note of a wall held at its limit shows under it while
        there is no error."""
        self.message.setText(text)
        limits = getattr(self, "limits", None)
        note = "" if text or limits is None else limits.note
        value_limits.show_note(getattr(self, "limit_label", None), note)
        if limits is not None:
            self.limit_ok_state(text)  # OK greyed while a refusal no wall can cure stays

    def members_failed(self):
        for member in self.members:
            obj = member.target
            if obj is None:
                return True
            state = list(getattr(obj, "State", []))
            if "Invalid" in state or "Error" in state:
                return True
        return False

    # -- OK / Cancel ------------------------------------------------------------------------
    def accept(self):
        try:
            self._timer.stop()
            if self.base is None:
                self.say(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
                return False
            if not self.has_picks():
                self.say(
                    tr("⚠ Select the faces to take away, or pick the body in the browser "
                    "to make it hollow.")
                )
                return False
            self.limit_accept()
            try:
                self._preview()
            finally:
                self.limit_accepted()
            obj = self.target
            if self.formula_errors or self.error or obj is None:
                self.show_status()
                return False
            state = list(obj.State)
            if "Invalid" in state or "Error" in state or not obj.Shape.isValid():
                self.show_status()
                return False
            if self.members_failed():
                self.show_status()
                return False
            plastic.remember_links(obj, "shell", self.body)  # plastic-1: rule links
            return self.finish_ok()
        except Exception as exc:
            self.say("⚠ %s" % str(exc))
            return False

    def cleanup(self):
        self.limit_cancel()
        self._drop_why()
        value_limits.busy(self, False)
        self.live_drop()
        self._remove_arrows()
        self._drop_snap()
        self.value_boxes.discard()
        super().cleanup()


# -- command -----------------------------------------------------------------------------
class ShellCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Shell"),
            "ToolTip": tr("Hollow out the part: click the faces to take away (or pick the body), "
            "set the wall thickness inside, outside or both, with a live preview"),
            "Pixmap": ui_icon_path("shell"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start()
        except Exception as exc:
            warn("Shell could not start: %s" % exc)


def start():
    """Run Shell: faces or a body selected beforehand are taken at once; with nothing
    selected the dialog opens and waits for picks."""
    selection = pickpanel.capture_selection()
    picked_body = pickpanel.selected_body()
    if not commands.finish_open_dialog():
        return None
    doc = App.ActiveDocument
    if doc is None:
        return None
    body, base = start_body(picked_body)
    if base is None:
        commands.tell(tr("Shell needs a solid: make one first (Create Sketch, then Extrude)."))
        return None
    pickpanel.activate(body)
    pickpanel.reselect(selection)
    picks = [(obj, short) for obj, short, _p in pickpanel.selection_entries(doc)]
    panel = None
    try:
        panel = ShellPanel(doc, picks=picks, body=body)
        Gui.Control.showDialog(panel)
    except Exception:
        if panel is not None and not panel._closed:
            try:
                panel.reject()
            except Exception:
                pass
        raise
    log("shell started with %d pick(s)" % len(picks))
    return panel


def edit_shell(obj):
    """Timeline double-click: the Shell dialog on the existing shell."""
    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(ShellPanel(obj.Document, feature=obj))
    except Exception as exc:
        warn("could not edit %s: %s" % (obj.Label, exc))


COMMANDS = {"Fission180_Shell": ShellCommand}
EDITORS = {shelling.NATIVE: edit_shell, "Fission180::" + shelling.KIND: edit_shell}

try:
    from . import shell_rescue

    if App.GuiUp:
        shell_rescue.install()  # a FreeCAD shell an earlier edit broke becomes Fission 180's
except Exception as _exc:  # pragma: no cover
    warn("shell watch: %s" % _exc)
