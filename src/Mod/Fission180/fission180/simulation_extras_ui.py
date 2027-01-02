# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of SIMULATION's Linear and Angular Global Load, Point Mass (Auto) and (Manual),
Rigid Body Connector and Bolt Connector (the engine side: simulation_extras.py).

One dialog class, ExtraPanel, with a selection box for each thing the command needs (a bolt's
head and nut): a click in the 3D view fills the blue box, then the next empty one turns blue.
Picking, preview, OK (one undo step), Cancel and Edit work as in Structural Loads
(simulation_panels.ItemPanel)."""

import FreeCADGui as Gui

from . import bodies, commands, hole_common, log, pickpanel, warn
from . import simulation_core as core
from . import simulation_extras as extras
from . import simulation_extras_core as xcore
from . import simulation_panels as panels
from . import simulation_setup_core as score
from .compat import QtWidgets
from .i18n import tfmt, tjoin, tr, trn

ANY = tr("Click faces, edges or corners")
# kind: [(role, title, text while empty)], or a callable of the options
BOXES = {
    "linear_global": [("to", tr("Reference"), tr("Click a flat face or a straight edge"))],
    "angular_global": [("to", tr("Axis"), tr("Click a round face, an edge or a flat face"))],
    "point_mass_auto": [
        ("body", tr("Bodies"), tr("Click the bodies to replace")),
        ("to", tr("Faces"), tr("Click the faces that carry them")),
    ],
    "point_mass": [("to", tr("Faces"), tr("Click the faces that carry it"))],
    "rigid_connector": [
        ("anchor", tr("Anchor Point"), tr("Click a corner, a round edge or a face")),
        ("to", tr("Join"), ANY),
    ],
    "bolt_connector": [
        ("head", tr("Bolt Head"), tr("Click the hole's edge under the head")),
        ("nut", tr("Nut"), tr("Click the hole's edge on the other side")),
    ],
}
ONE = {"anchor", "head", "nut", "axis"}  # (a new click replaces the pick)
NOTES = {
    "linear_global": tr("Every body feels it by its mass, like gravity: the arrow is the way the "
    "material is pushed (in a car that brakes, forwards)."),
    "angular_global": tr("Velocity pulls every bit of the part outwards from the axis. Acceleration "
    "(right-hand rule about the axis) leaves the material behind, against the turn."),
    "point_mass_auto": tr("The bodies leave the study; their mass, at their centre of mass, pulls "
    "on the faces. It weighs only with Gravity or a global load on."),
    "point_mass": tr("A mass you did not model, at a point, carried by the faces. It weighs only "
    "with Gravity or a global load on."),
    "rigid": tr("What you pick moves as one stiff piece with the anchor point."),
    "interpolation": tr("The anchor (a corner) moves as the picks do on average; they stay free to "
    "bend."),
    "nut": tr("The bolt is not a body: it joins the parts from under its head to its nut. Give the "
    "parts a Separation contact so the joint can open."),
    "threaded": tr("The bolt joins its head to the thread's face. Give the parts a Separation "
    "contact so the joint can open."),
}


def _counted(kind, n):
    if kind == "edges":
        return trn("{n} edge", "{n} edges", n)
    if kind == "vertices":
        return trn("{n} corner", "{n} corners", n)
    return trn("{n} face", "{n} faces", n)


class ExtraPanel(pickpanel.PickPanel):
    """The dialog of one kind (BOXES), new or Edit."""

    simulation_dialog = True
    last = None
    BOXES, NOTES = BOXES, NOTES

    def __init__(self, doc, study, category, kind, item=None, initial=()):
        info = core.kind_info(category, kind)
        self.title = info["title"]
        self.icon = score.item_icon(category, kind)
        super().__init__(doc, "Edit %s" % item.Label if item is not None else self.title)  # no-tr (the undo step)
        ExtraPanel.last = self
        sim = panels._sim()
        self.study, self.category, self.kind, self.item = study, category, kind, item
        self.editing = item is not None
        self.made = None
        self.gone = 0
        self.boxes = self.BOXES[kind]
        self.picks = {role: [] for role, _t, _e in self.boxes}
        self.opts = core.options(category, kind)
        if item is not None:
            self.opts = core.options(category, kind, sim.item_data(item)["options"])
            for role, (obj, names, _moved) in zip(self._roles_of(item), sim.resolve_picks(item)):
                self.gone += not names
                self.picks.setdefault(role, []).extend((obj, n) for n in names)
        self.study_names = {b.Name for b in sim.chosen_bodies(study)}
        self.units = panels.doc_units(doc)
        if item is None and "mass" in self.opts:  # (1 kg, or 1 lb in a design in inches)
            self.opts["mass"] = score.unit_factor("mass", self.units.get("mass"))
        self.form.setObjectName("Fission180SimExtraPanel")
        self.fields, self.rows, self.selects = {}, {}, {}
        self.active = self.boxes[0][0]
        getattr(self, "_build_" + kind)()
        note = self.note = QtWidgets.QLabel()
        note.setWordWrap(True)
        note.setStyleSheet(panels.HINT_STYLE)
        self.layout.addRow(note)
        self.finish_layout()
        self._show_rows()
        self.start_picking()
        for obj, short, _point in initial or ():
            self._take(obj, short)
        self._advance()
        self._sync()
        self._update_text()
        self.schedule()

    def _roles_of(self, item):
        """The box each pick of the item belongs to."""
        return extras.roles_of(item)

    # -- the rows ------------------------------------------------------------------------------
    def _box(self, role):
        title, empty = next((t, e) for r, t, e in self.boxes if r == role)
        field = hole_common.SelectionField(self, role, empty)
        field.button.setObjectName("Fission180Sim_pick_" + role)
        field.clear.setObjectName("Fission180Sim_clear_" + role)
        self.selects[role] = field
        self._add(("pick", role), title, field.widget)

    def _add(self, key, title, widget):
        self.layout.addRow(title, widget)
        self.rows[key] = (self.layout.labelForField(widget), widget)

    def _show(self, key, on):
        for widget in self.rows.get(key, ()):
            if widget is not None:
                widget.setVisible(bool(on))

    def _choice(self, name, title, rows, value, tip=""):
        box = QtWidgets.QComboBox()
        box.setObjectName("Fission180Sim_" + name)
        for text, data in rows:
            box.addItem(text, data)
        box.setCurrentIndex(max(0, box.findData(value)))
        if tip:
            box.setToolTip(tip)
        box.currentIndexChanged.connect(self._changed)
        self.fields[name] = box
        self._add(name, title, box)

    def _number(self, name, title, value, family, tip="", key=None):
        field = panels._number_field(name, value, family, tip, self.units.get(family))
        field.editingFinished.connect(self.schedule)
        self.fields[name] = field
        self._add(key or name, title, field)
        return field

    def _auto_number(self, name, title, value, tip):
        """A length worked out from the picks until one is typed (emptied: worked out again).
        0 in the options = worked out."""
        field = self._number(name, title, value, "length", tip)
        field.setProperty("auto", not value)
        field.textEdited.connect(lambda text, f=field: f.setProperty("auto", not text.strip()))
        return field

    def _vector_rows(self, about_axis):
        for axis, value in zip("xyz", self.opts["vector"]):
            title = tr("Axis {axis}", axis=axis.upper()) if about_axis else tr("Direction {axis}", axis=axis.upper())
            self._number("v" + axis, title, value, "number")

    def _point_rows(self):
        for axis, value in zip("xyz", self.opts["point"]):
            field = self._number("p" + axis, tr("Point {axis}", axis=axis.upper()), value, "length")
            field.textEdited.connect(self._point_typed)

    def _flip(self, tip):
        button = panels._toggle("flip", tr("Flip Direction"), self.opts["flip"], tip)
        button.toggled.connect(lambda _on: self.schedule())
        self.fields["flip"] = button
        self.layout.addRow(button)

    def _direction_rows(self, box, about_axis, tip):
        self._choice(
            "direction", tr("Direction Type"), [(tr("Vector"), "vector"), (box, "normal")],
            self.opts["direction"], tip,
        )
        self._box("to")
        self._vector_rows(about_axis)

    def _build_linear_global(self):
        self._direction_rows(
            tr("Normal"), False, tr("Vector: typed. Normal: into a flat face, or along an edge")
        )
        self._number("magnitude", tr("Magnitude"), self.opts["magnitude"], "acceleration",
                     tr("9.81 m/s^2 is one g; g can be typed: 5 g"))
        self._flip(tr("Push the other way"))

    def _build_angular_global(self):
        self._direction_rows(
            tr("Pick"), True, tr("Vector: typed. Pick: a round face's axis, an edge, or square to a "
            "flat face at its middle"),
        )
        self._point_rows()
        self._number("velocity", tr("Velocity"), self.opts["velocity"], "angular velocity",  # no-tr
                     tr("rad/s, rpm or deg/s: 3000 rpm"))
        self._number("acceleration", tr("Acceleration"), self.opts["acceleration"],
                     "angular acceleration",  # no-tr
                     tr("rad/s^2; 0 when it turns at a steady speed"))
        self._flip(tr("Turn the other way (matters for the acceleration)"))

    def _build_point_mass_auto(self):
        self._box("body")
        self._box("to")

    def _build_point_mass(self):
        self._box("to")
        self._number("mass", tr("Mass"), self.opts["mass"], "mass",
                     tr("Another unit can be typed with the number: 500 g, 2 lb, 8 oz"))
        self.follow_point = not self.editing  # (the faces' middle until a point is typed)
        self._point_rows()

    def _build_rigid_connector(self):
        self._choice("subtype", tr("Type"), [(tr("Rigid Body"), "rigid"), (tr("Interpolation"), "interpolation")],
                     self.opts["subtype"])
        self._box("anchor")
        self._box("to")
        holder = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        for axis in "xyz":
            button = panels._toggle(
                axis, "U" + axis, self.opts[axis], tr("Pass on the movement along {axis}", axis=axis.upper())
            )
            button.toggled.connect(lambda _on: self.schedule())
            row.addWidget(button)
            self.fields[axis] = button
        self.layout.addRow(tr("Directions"), holder)

    def _build_bolt_connector(self):
        opts = self.opts
        self._choice("subtype", tr("Type"), [(tr("With Nut"), "nut"), (tr("Threaded Hole"), "threaded")],
                     opts["subtype"])
        self._box("head")
        self._box("nut")
        self._auto_number("diameter", tr("Bolt Diameter"), opts["diameter"],
                          tr("The hole's, until you type one; empty it for the hole's again"))
        self._auto_number("head_diameter", tr("Head Diameter"), opts["head_diameter"],
                          tr("1.5 x the bolt's, until you type one: how wide the head and nut press"))
        self._choice("material", tr("Bolt Material"),
                     [(row[0], key) for key, row in core.BOLT_MATERIALS.items()], opts["material"])
        self._number("washer_head", tr("Head Washer"), opts["washer_head"], "length",
                     tr("Its height: it makes the bolt longer"))
        self._number("washer_nut", tr("Nut Washer"), opts["washer_nut"], "length",
                     tr("Its height: it makes the bolt longer"))
        self._choice("preload", tr("Preload"),
                     [(tr("None"), "none"), (tr("Axial Force"), "axial"), (tr("Torque"), "torque")],
                     opts["preload"], tr("How far the bolt is tightened before the loads act"))
        self._number("force", tr("Force"), opts["force"], "force")
        self._number("torque", tr("Torque"), opts["torque"], "moment", tr("What the wrench turns with"))
        self._number("friction", tr("Friction Coefficient"), opts["friction"], "number",
                     tr("Of the thread and the head: about 0.2 dry, 0.15 oiled"))

    def _show_rows(self):
        """The rows the chosen types use."""
        fields = self.fields
        if "direction" in fields:
            normal = fields["direction"].currentData() == "normal"
            self._show(("pick", "to"), normal)
            for axis in "xyz":
                self._show("v" + axis, not normal)
                self._show("p" + axis, not normal)
        if self.kind == "bolt_connector":
            preload = fields["preload"].currentData()
            self._show("force", preload == "axial")
            self._show("torque", preload == "torque")
            self._show("friction", preload == "torque")
            threaded = fields["subtype"].currentData() == "threaded"
            self._show("washer_nut", not threaded)
            self.selects["nut"].empty = (
                tr("Click the round face of the thread")
                if threaded
                else tr("Click the hole's edge on the other side")
            )
            label = self.rows[("pick", "nut")][0]
            if label is not None:
                label.setText(tr("Thread") if threaded else tr("Nut"))
        key = fields["subtype"].currentData() if "subtype" in fields else self.kind
        self.note.setText(self.NOTES.get(key, ""))

    def _changed(self, *_a):
        try:
            self._show_rows()
            for role in self.picks:  # (what the new type cannot take is dropped)
                self.picks[role] = [
                    p for p in self.picks[role] if self._fits(role, p[0], p[1])
                ]
            self._advance()
            self._sync()
            self._update_text()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _point_typed(self, *_a):
        self.follow_point = False

    # -- picking -------------------------------------------------------------------------------
    def start_picking(self):
        super().start_picking()
        try:
            if self.gate is not None:
                hole_common.remove_gate(self.gate)
            self.gate = panels._Gate(self)
            Gui.Selection.addSelectionGate(self.gate)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (self.title, exc))

    def _takes_picks(self):
        box = self.fields.get("direction")
        return box is None or box.currentData() == "normal"

    def _fits(self, role, obj, short):
        """Whether the box `role` takes this element (or, for bodies, the body)."""
        if role == "body":
            return True
        kind = panels.element_kind(short)
        info = core.kind_info(self.category, self.kind)
        rule = (info.get("roles") or {}).get(role) or info
        if kind not in rule["targets"]:
            return False
        try:
            element = obj.Shape.getElement(short)
        except Exception:
            return False
        subtype = self.fields["subtype"].currentData() if "subtype" in self.fields else None
        if core.kind_info(self.category, self.kind).get("family") == "global":
            axis = extras.element_axis(element)
            if self.kind == "linear_global" and kind == "faces":
                return axis is not None and element.Surface.TypeId == "Part::GeomPlane"
            return axis is not None
        if role == "anchor" and subtype == "interpolation":
            return kind == "vertices"
        if role == "anchor" and kind == "edges":
            return hasattr(element.Curve, "Center")
        if role == "head":
            return hasattr(element.Curve, "Radius")
        if role == "nut":
            if subtype == "threaded":
                return kind == "faces" and panels.surface_kind(obj, short) == "cylinder"
            if kind == "edges":
                return hasattr(element.Curve, "Radius")
            return panels.surface_kind(obj, short) == "plane"
        return True

    def allow(self, obj, short):
        if obj is None or not short or not self._takes_picks():
            return False
        body = bodies.body_of(obj)
        if body is None or body.Name not in self.study_names:
            return False
        return self._fits(self.active, obj, short) or any(
            panels.body_pick(obj, short) in rows for rows in self.picks.values()
        )

    def _pick_of(self, role, obj, short):
        if role == "body":
            body = bodies.body_of(obj)
            return (body, "") if body is not None else None
        return panels.body_pick(obj, short)

    def _take(self, obj, short):
        """Put a pick in the active box (one that is there already is dropped)."""
        body = bodies.body_of(obj)
        if body is None or body.Name not in self.study_names or not self._takes_picks():
            return False
        plain = panels.body_pick(obj, short)
        for role, rows in self.picks.items():
            if plain in rows and role != "body":
                rows.remove(plain)
                return True
        role = self.active
        if not self._fits(role, obj, short):
            return False
        found = self._pick_of(role, obj, short)
        if found is None:
            return False
        if not found[1] and found in self.picks[role]:  # (a body clicked again)
            self.picks[role].remove(found)
        elif role in ONE or core.kind_info(self.category, self.kind).get("family") == "global":
            self.picks[role] = [found]
            self._advance()
        else:
            self.picks[role].append(found)
        return True

    def _advance(self):
        """The next empty box takes the clicks (a filled one that takes many keeps them)."""
        roles = [r for r, _t, _e in self.boxes]
        if self.picks[self.active]:
            empty = [r for r in roles if not self.picks[r]]
            if empty and self.active in ONE:
                self.active = empty[0]
        for role, field in self.selects.items():
            field.set_active(role == self.active)

    def picks_changed(self, added, dropped):
        changed = False
        for obj, short, _point in dropped:
            for role, rows in self.picks.items():
                found = self._pick_of(role, obj, short) if short or role == "body" else None
                if short and found and not found[1]:
                    continue  # (a face's selection put back by the sync)
                if found in rows:
                    rows.remove(found)
                    changed = True
        for obj, short, _point in added:
            changed = self._take(obj, short) or changed
        if changed:
            self.gone = 0
            self._update_text()
        return changed

    def shown(self):
        out, at = [], {}
        for role, rows in self.picks.items():
            for body, sub in rows:
                if not bodies.alive(body):
                    continue
                if not sub:
                    out.append((body, []))
                    continue
                target = getattr(body, "Tip", None) or body
                if target.Name not in at:
                    at[target.Name] = (target, [])
                    out.append(at[target.Name])
                at[target.Name][1].append(sub)
        return out if self._takes_picks() else []

    def activate(self, role):
        self.active = role
        for name, field in self.selects.items():
            field.set_active(name == role)

    def clear_field(self, role):
        try:
            self.picks[role] = []
            self.activate(role)
            self._sync()
            self._update_text()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _update_text(self):
        for role, field in self.selects.items():
            counts = {}
            whole = [b.Label for b, sub in self.picks[role] if not sub]
            for sub in (sub for _b, sub in self.picks[role] if sub):
                kind = panels.element_kind(sub)
                kind = kind if kind in ("edges", "vertices") else "faces"
                counts[kind] = counts.get(kind, 0) + 1
            field.set_text(
                tjoin(", ", whole + [_counted(kind, n) for kind, n in counts.items()]) or None
            )
        self._fill()

    def _fill(self):
        """The values that come from the picks until they are typed."""
        try:
            if self.kind == "bolt_connector" and self.picks["head"]:
                radius = extras.pick_element(*self.picks["head"][0]).Curve.Radius
                bolt, head = self.fields["diameter"], self.fields["head_diameter"]
                if bolt.property("auto"):
                    panels._put(bolt, 2.0 * radius)
                if head.property("auto"):
                    panels._put(head, max(1.5 * panels._value(bolt), 2.0 * radius))
            if self.kind == "point_mass" and self.follow_point and self.picks["to"]:
                middle = panels._glyphs()._centroid(self.picks["to"])
                for axis in "xyz":
                    panels._put(self.fields["p" + axis], round(getattr(middle, axis), 6))
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    # -- reading -------------------------------------------------------------------------------
    def refs_and_roles(self):
        if not self._takes_picks():
            return [], []
        refs, roles = [], []
        for role, _t, _e in self.boxes:
            refs += self.picks[role]
            roles += [role] * len(self.picks[role])
        return refs, roles

    def read_options(self):
        """(options, sentence or None) from the fields."""
        opts = dict(self.opts)
        fields = self.fields
        try:
            for name, widget in fields.items():
                if isinstance(widget, QtWidgets.QComboBox):
                    opts[name] = widget.currentData()
                elif isinstance(widget, QtWidgets.QPushButton):
                    opts[name] = bool(widget.isChecked())
            for name, widget in fields.items():
                if not isinstance(widget, QtWidgets.QLineEdit) or name in _TRIPLES:
                    continue
                if widget.property("auto"):
                    opts[name] = 0.0
                elif self._used(name, opts):
                    opts[name] = panels._value(widget)
            if opts.get("direction", "vector") == "vector":
                for key, start in (("vector", "v"), ("point", "p")):
                    if start + "x" in fields:
                        opts[key] = [panels._value(fields[start + a]) for a in "xyz"]
        except core.SimulationError as exc:
            return opts, str(exc)
        return core.options(self.category, self.kind, opts), None

    def _used(self, name, opts):
        preload = opts.get("preload")
        if name == "force":
            return preload == "axial"
        if name in ("torque", "friction"):
            return preload == "torque"
        if name == "washer_nut":
            return opts.get("subtype") != "threaded"
        return True

    def problems(self, opts):
        refs, roles = self.refs_and_roles()
        sim = panels._sim()
        found = core.check(self.category, self.kind, opts, sim.describe_picks(refs), roles)
        if not found and self.kind == "bolt_connector":
            try:
                extras.frame_of(opts, self.picks["head"], self.picks["nut"], self.title)
            except core.SimulationError as exc:
                found = [str(exc)]
        return found

    def _waiting(self):
        """The boxes (as in BOXES) that still need a click."""
        return [b for b in self.boxes if not self.picks[b[0]]] if self._takes_picks() else []

    def _preview(self):
        self._fill()
        opts, problem = self.read_options()
        refs, roles = self.refs_and_roles()
        panels._glyphs().preview(self.doc, self.category, self.kind, opts, refs, roles)
        waiting = self._waiting()
        if problem:
            self.say(problem, True)
        elif self.gone:
            self.say(tr("What it was on is gone (the design changed): pick it again."), True)
        elif waiting:
            _r, title, empty = waiting[0]
            self.say(tfmt("{title}: {what}.", title=title, what=core.after_colon(empty)))
        else:
            found = self.problems(opts)
            self.say(tjoin(" ", found) or self._result(opts), bool(found))

    def _result(self, opts):
        """What it comes to, in numbers."""
        try:
            if self.kind == "point_mass_auto":
                mass, _at = extras.bodies_mass(self.study, [b for b, _s in self.picks["body"]])
                return tr("They weigh {mass}.", mass=score.format_quantity(mass, "mass", 4, self.units.get("mass")))
            if self.kind == "bolt_connector":
                frame = extras.frame_of(opts, self.picks["head"], self.picks["nut"])
                size = {"diameter": core.fmt(frame["diameter"]), "length": core.fmt(frame["length"])}
                force = xcore.bolt_force(opts, frame["diameter"])
                if force:
                    return tr("Bolt {diameter} mm, {length} mm long, preload {force} N.", force=core.fmt(force), **size)
                return tr("Bolt {diameter} mm, {length} mm long.", **size)
        except core.SimulationError as exc:
            return str(exc)
        except Exception:
            pass
        return ""

    def say(self, text, error=False):
        try:
            self.message.setStyleSheet(panels.ERROR_STYLE if error else panels.HINT_STYLE)
            self.message.setText(text)
        except RuntimeError:
            pass

    def feature(self):
        return None

    # -- OK / Cancel ---------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        panels._flush_picks(self)
        try:
            if not bodies.alive(self.study) or (self.editing and not bodies.alive(self.item)):
                self.say(tr("It is gone (undone or deleted)."), True)
                return False
            self._fill()
            opts, problem = self.read_options()
            found = [problem] if problem else self.problems(opts)
            if found:
                self.say(tjoin(" ", found), True)
                return False
            refs, roles = self.refs_and_roles()
            sim = panels._sim()
            if self.editing:
                sim.update_item(self.item, refs=refs, opts=opts, roles=roles)
                self.made = self.item
            else:
                self.made = sim.add_item(
                    self.study, self.category, self.kind, refs, opts, roles=roles
                )
            self._keep()
        except core.SimulationError as exc:
            self.say(str(exc), True)
            return False
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.say(tr("It could not be kept: {error}", error=str(exc)), True)
            return False
        label = self.made.Label
        self.finish_ok()
        log("%s %s" % ("edited" if self.editing else "added", label))
        panels._ui().refresh()
        return True

    def _keep(self):
        """More to keep with the item just made or changed (in the same undo step)."""

    def reject(self):
        done = super().reject()
        panels._ui().refresh()
        return done

    def cleanup(self):
        try:
            panels._glyphs().clear_preview()
        except Exception:
            pass
        super().cleanup()


_TRIPLES = {start + a for start in "vp" for a in "xyz"}


def open_extra(study, category, kind, item=None):
    """The dialog of a global load, point mass or connector (Edit when `item` is given)."""
    from . import simulation_dialogs

    doc = study.Document
    initial = panels._initial_picks(doc) if item is None else ()
    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    try:
        panel = ExtraPanel(doc, study, category, kind, item=item, initial=initial)
    except Exception as exc:
        warn("%s: %s" % (kind, exc))
        return None
    Gui.Control.showDialog(panel)
    return panel
