# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Objects To Cut row for Revolve, Sweep and Loft (wave 4), and Box, Cylinder,
Sphere, Torus, Coil, Pipe and Gear (2026-12-18, primitive_bodies.py): the bodies a Join, Cut
or Intersect acts on, the way Extrude's "Bodies to Cut" row works (extrude_ui.py).

The row lists the bodies the feature's solid passes through (a Join: also those it only
touches face to face), as "2 bodies" and their names. Click the row, then click a body in
the 3D view to leave it out or take it back; while the row takes the clicks, the bodies it
lists show as see-through blue copies (a picture only). A Cut shows the solid it takes
away in see-through red while the dialog is open, as Extrude does (show_cut). The document side is
extrude_bodies.py (bodies_in_way, participants_of, the hidden follower steps); the wording
and the click rules are extrude_bodies_core.py. Never lets an exception out (warn()).
"""

from . import bodies, extrude_bodies, log, warn
from . import extrude_bodies_core as core
from .compat import QtCore, QtWidgets
from .i18n import tr

# what a dialog calls what it makes, inside a sentence (the primitives' names come as they are: primitives.word)
WHAT = {
    "part": tr("part", about="noun: what a code makes"),
    "loft": tr("loft", about="noun"),
    "pipe": tr("pipe", about="noun"),
    "revolve": tr("revolve", about="noun"),
    "sweep": tr("sweep", about="noun"),
}
OPENING = 0.08  # seconds an opening dialog asks about the bodies in the way; the rest is asked once it is open


def hidden_source(panel):
    """True when the profile's body of a NEW revolve / sweep / loft (the dialog's
    _source_body(), else its body) holds a solid the person hid (wave 7, fix-9). Fusion
    leaves a hidden body alone: the automatic operation does not count it (New Body), the
    row does not list it, no preview is built in it. An edit keeps its own body."""
    try:
        if getattr(panel, "editing", False):
            return False
        source = getattr(panel, "_source_body", None)
        body = source() if source is not None else getattr(panel, "body", None)
        return body is not None and bodies.solid_hidden(body)
    except Exception as exc:
        warn("hidden body: %s" % exc)
        return False


def hidden_work_body(panel, body, operation, tool_fn=None):
    """For a dialog that acts on one work body (Box, Cylinder, Sphere, Torus, Coil, Gear,
    Pipe): (the operation to build, the refusal, the note). A NEW step whose work body
    holds a solid the person hid leaves it alone, as Extrude does (wave 7, fix-9 / fix-10):
    a Cut or Intersect is refused with the reason (nothing is built in the hidden body: it
    was cut, unseen), a Join makes a new body and says why (extrude_bodies.hidden_note).
    tool_fn() gives the step's solid (design coordinates) or None; a Join that does not
    even touch the body makes a new body anyway, without the note. Otherwise (operation,
    "", "")."""
    try:
        if operation not in ("join", "cut", "intersect") or body is None:
            return operation, "", ""
        if getattr(panel, "editing", False) or not bodies.solid_hidden(body):
            return operation, "", ""
        note = extrude_bodies.hidden_note(bodies.list_names([body]), operation)
        if operation != "join":
            return operation, note, ""
        try:
            tool = tool_fn() if tool_fn is not None else None
        except Exception:
            tool = None
        if tool is not None:
            shape = bodies.global_shape(body, copy=False)
            if not extrude_bodies._overlaps(shape, tool, True):
                note = ""
        return "new_body", "", note
    except Exception as exc:
        warn("hidden body: %s" % exc)
        return operation, "", ""


class BodiesRow:
    """One dialog's Objects To Cut row. `field` is the dialog's selection box named
    "bodies" (it calls panel.activate("bodies") / panel.clear_field("bodies")); `what`
    names the feature in messages ("revolve", "sweep", "loft", "box"...)."""

    def __init__(self, panel, form, field, what):
        self.panel = panel
        self.field = field
        self.what = WHAT.get(what, what)
        self.label = QtWidgets.QLabel(core.row_label("cut"))
        field.button.setToolTip(
            tr("The bodies this {what} changes. Click here, then click a body in the view to leave "
            "it out or take it back.", what=self.what)
        )
        form.addRow(self.label, field.widget)
        self.names = QtWidgets.QLabel("")
        self.names.setWordWrap(True)
        form.addRow(self.names)
        self.saved = None  # editing (extrude_bodies.Saved): what the step left out, not worked out yet
        self._excluded = set()
        self.stored = None  # editing: the names the step was saved with
        self.way = None  # (names it passes through, names it touches), or None
        self.meets = None  # does the step touch this body? Where `way` cannot tell (set_way)
        self.problem = ""  # e.g. a cut that goes through no body (OK refused)
        self.hidden = []  # names of the hidden bodies left out, nothing shown in the way
        self.highlight = None
        self.closed = False
        self._shown = None  # what show() was asked last ...
        self._listed = None  # ... and the bodies told by then (Saved.listed)
        self.paused = False  # body hiding paused while a Join merges bodies (see built())
        self.tool = None  # the feature's solid at the last test (design coordinates)
        self.cut_view = None  # the red cut preview (cut_preview.CutPreview)

    @property
    def excluded(self):
        """The names of the bodies in the way that were clicked away."""
        if self.saved is not None:
            saved, self.saved = self.saved, None
            try:
                self._excluded = saved.left_out()
            except Exception as exc:
                warn("%s bodies left out: %s" % (self.what, exc))
        return self._excluded

    @excluded.setter
    def excluded(self, names):
        self.saved = None
        self._excluded = set(names)

    # -- reading an existing step -------------------------------------------------------
    def read(self, stored, feature):
        """Editing: start from the step's saved list (`stored`: bodies or None for a step
        made before it could act on several bodies: its own body). A step saved as a New
        Body has no list: switched to Join or Cut, it acts on every body in its way."""
        if self.panel.options.get("operation") not in ("join", "cut", "intersect"):
            self.stored = None
        elif stored is not None:
            self.stored = [b.Name for b in stored]
        else:
            body = bodies.body_of(feature) if feature is not None else None
            self.stored = [body.Name] if body is not None else None

    # -- the bodies in the way ----------------------------------------------------------
    def update(self, tool_fn, lead):
        """Test which bodies the solid tool_fn() passes through (before `lead`, the step
        previewed or edited)."""
        self.tool = None
        try:
            tool = tool_fn()
            self.tool = tool
            found = extrude_bodies.bodies_in_way(self.panel.doc, tool, lead)
            self.way = extrude_bodies.Names(found)
        except Exception as exc:
            self.way = None
            log("%s bodies: not told (%s)" % (self.what, exc))
            return
        self._take_stored()

    def set_way(self, through, touching, tool=None, meets=None):
        """The bodies in the way as the dialog worked them out itself (a Coil: points along
        its middle, its swept solid is slow to build at every change): [bodies it passes
        through], [bodies it passes through or touches]; meets(body): does it touch that one."""
        self.tool = tool
        self.meets = meets
        self.way = ([b.Name for b in through], [b.Name for b in touching])
        self._take_stored()

    def _take_stored(self):
        if self.stored is not None:
            # Editing: bodies clicked away before stay away.
            operation = self.panel.options.get("operation")
            if isinstance(self.way, extrude_bodies.Names):
                self.saved = extrude_bodies.Saved(self.way, operation, self.stored)
                if not self.saved.advance(OPENING):
                    QtCore.QTimer.singleShot(0, self._ask_on)
            else:
                self.excluded = core.excluded_for_edit(self.touched(operation), self.stored)
            self.stored = None

    def _ask_on(self):
        """The dialog is open: the bodies not told yet, one after the other between what the person does."""
        try:
            if self.closed or self.saved is None:
                return
            if not self.saved.advance(0.0):
                QtCore.QTimer.singleShot(0, self._ask_on)
            elif self.saved.listed() != self._listed:  # (once, at the end: drawing the row takes longer than asking)
                self.told()
        except Exception as exc:
            warn("%s bodies: %s" % (self.what, exc))

    def told(self):
        """More is known of the bodies in the way: the row shows it."""
        if self._shown is not None:
            self.show(*self._shown)

    def touched(self, operation):
        if self.way is None:
            return None
        return self.way[1] if operation == "join" else self.way[0]

    def _opening(self, operation):
        """The row still shows an edited step as it was saved."""
        saved = self.saved
        return saved is not None and saved.names is self.way and saved.which == (operation == "join")

    def in_way(self, operation):
        """The names in the step's way as far as they are told (touched(): all, exactly)."""
        return self.saved.listed() if self._opening(operation) else self.touched(operation)

    def listed(self, operation):
        """The names the step acts on as far as they are told; None as touched()."""
        if self._opening(operation):
            return [name for name in self.saved.listed() if name in self.saved.stored]
        touched = self.touched(operation)
        if touched is None:
            return self.stored  # (editing, not asked yet: the bodies it was saved with)
        return core.participants(touched, self.excluded)

    def hidden_reached(self):
        """The hidden bodies the solid of the last test passes through or touches (left out
        of the bodies to change: hidden_note names them)."""
        tool = self.tool
        if tool is None:
            return []
        lead = getattr(self.panel, "target", None)
        return extrude_bodies.hidden_reached(self.panel.doc, lambda _reach: tool, lead)

    def for_build(self, operation):
        """options["bodies"] for the build: the bodies in the way minus those clicked away;
        None when it cannot be told or the operation acts on no body (the profile's body
        only, as before). Raises ValueError when every body was clicked away."""
        self.problem = ""
        self.hidden = []
        if operation not in ("join", "cut", "intersect"):
            return None
        touched = self.touched(operation)
        if touched is None:
            return None
        if not touched:
            hidden = self.hidden = self.hidden_reached()
            if operation == "join":
                return []  # a Join that touches no shown body makes a new body (the build)
            self.problem = extrude_bodies.nothing_touched(
                {"operation": operation}, self.what, None, hidden=hidden
            )
            if hidden_source(self.panel) or (hidden and not getattr(self.panel, "editing", 0)):
                # (wave 7, fix-9) never a preview inside a hidden body; (fix-10) nor a cut of
                # the profile's own body when only hidden bodies are in the way. A sketch
                # drawn on an origin plane while the body was hidden is in an empty body
                # beside it: FreeCAD's Groove there showed the revolved solid, and the dialog
                # said "There is no solid to cut yet" of the Hot End's bore. Nothing is
                # built; the reason shows.
                raise ValueError(self.problem)
            return None
        names = core.participants(touched, self.excluded)
        if touched and not names:
            raise ValueError(
                tr("{row} is empty. Click it, then click a body to take it back.", row=core.row_label(operation))
            )
        found = [self.panel.doc.getObject(n) for n in names]
        return [b for b in found if b is not None]

    # -- what the row shows ----------------------------------------------------------------
    def show(self, operation, active, has_picks):
        try:
            self._show(operation, active, has_picks)
        except Exception as exc:
            warn("%s bodies row: %s" % (self.what, exc))

    def _show(self, operation, active, has_picks):
        self._shown = (operation, active, has_picks)
        self._listed = self.saved.listed() if self.saved is not None else None
        label = core.row_label(operation)
        visible = bool(label) and has_picks
        for widget in (self.label, self.field.widget, self.names):
            widget.setVisible(visible)
        if not visible:
            self._highlight([])
            return
        self.label.setText(label)
        names = self.listed(operation)
        if names is None:
            body = self.panel.body
            names = [body.Name] if body is not None and not hidden_source(self.panel) else []
        self._highlight(names if active else [])
        # (two bodies of one name, each its component's first: "Body1 (Bracket)")
        found = [self.panel.doc.getObject(name) for name in names]
        if all(obj is not None for obj in found):
            labels = bodies.list_names(found)
        else:
            labels = [obj.Label if obj is not None else n for n, obj in zip(names, found)]
        self.field.set_text(core.count_text(len(labels)))
        elsewhere = self._elsewhere() if operation == "join" else ""
        if self.hidden:  # (wave 7, fix-10) it reaches hidden bodies: say so
            passes = tr("The {what} goes through no shown body.", what=self.what)
        else:
            passes = tr("The {what} goes through no body.", what=self.what)
        text = extrude_bodies.row_text(labels, operation, passes, elsewhere, bool(self.hidden))
        if not labels and self.hidden and operation == "join":  # (a refused Cut says it in the dialog's message)
            text += "\n" + extrude_bodies.hidden_note(self.hidden, operation)
        if active:
            text += "\n" + tr("Click a body to leave it out or take it back.")
        self.names.setText(text)

    def _elsewhere(self):
        """A Join leaves out the body of the face picked, which is in another component: the sentence that says so."""
        home = getattr(self.panel, "_source_body", None) or getattr(self.panel, "_home_body", None)
        if home is None or self.way is None:
            return ""
        meets = self.meets or getattr(self.way, "meets", None)
        lead = getattr(self.panel, "target", None)
        return extrude_bodies.left_in_component(home(), meets, lead) if meets is not None else ""

    def _highlight(self, names):
        if self.closed:
            return
        try:
            from . import cut_preview

            if not names:
                if self.highlight is not None:
                    self.highlight.clear()
                return
            shapes = []
            lead = getattr(self.panel, "target", None)
            for name in names:
                body = self.panel.doc.getObject(name)
                if body is None:
                    continue
                try:
                    shape = extrude_bodies.before_shape(body, lead, shown=True)
                except Exception:
                    shape = None
                if shape is None or shape.isNull() or not shape.Solids:
                    shape = bodies.global_shape(body)
                shapes.append(shape)
            if self.highlight is None:
                import FreeCADGui as Gui

                self.highlight = cut_preview.BodyHighlight(Gui.ActiveDocument.ActiveView)
            self.highlight.show(shapes)
        except Exception as exc:
            warn("%s bodies highlight: %s" % (self.what, exc))

    def built(self, lead):
        """After a build: a Join that merges bodies, or a cut that takes all of one, keeps
        them shown while the dialog is open (the used-up body would vanish from under the
        next click), as Extrude does. Hiding resumes when the dialog closes."""
        try:
            on = False
            self._lead = lead
            if lead is not None and extrude_bodies._alive(lead):
                followers = extrude_bodies.followers_of(lead)
                on = any(extrude_bodies.is_merge(f) for f in followers)
                on = on or bool(extrude_bodies.used_up_by(lead))
            self._pause(on)
        except Exception as exc:
            warn("%s bodies: %s" % (self.what, exc))

    def _own_steps(self):
        """The step and the hidden steps it drives in other bodies: the bodies they use up
        stay listed in the browser while the dialog is open."""
        lead = getattr(self, "_lead", None)
        if lead is None or not extrude_bodies._alive(lead):
            return []
        return [lead] + extrude_bodies.followers_of(lead)

    def _pause(self, on):
        doc = self.panel.doc
        if on and not self.paused:
            bodies.pause(doc, own=self._own_steps)
            self.paused = True
        elif not on and self.paused:
            bodies.resume(doc)
            self.paused = False

    def show_cut(self, operation, failed):
        """Fusion shows a cut in red while the dialog is open: the solid the feature takes
        away, drawn over the part (a picture only; the features keep their colours)."""
        if self.closed:
            return
        try:
            from . import cut_preview

            shape = self.tool if operation == "cut" and not failed else None
            if shape is None or shape.isNull() or not shape.Solids:
                if self.cut_view is not None:
                    self.cut_view.clear()
                return
            if self.cut_view is None:
                import FreeCADGui as Gui

                self.cut_view = cut_preview.CutPreview(Gui.ActiveDocument.ActiveView)
            self.cut_view.show(shape)
        except Exception as exc:
            warn("%s cut preview: %s" % (self.what, exc))

    # -- clicks -----------------------------------------------------------------------------
    def picked(self, obj, operation):
        """A click on a body with the row active: leave it out or take it back. Returns
        what to say in the dialog ("" when it worked)."""
        body = bodies.body_of(obj)
        solid = bodies.is_body(obj) or "BaseFeature" in obj.PropertiesList
        if body is None or not solid:  # a sketch or a plane is no body
            return tr("Click a body to leave it out or take it back.")
        touched = self.touched(operation) or []
        excluded, what = core.toggle(touched, self.excluded, body.Name)
        if what == "not_in_way":
            return tr("{body} is not in the {what}'s way, so it cannot change it.", body=body.Label, what=self.what)
        self.excluded = excluded
        log(
            "%s: %s %s" % (self.what, body.Label, "left out" if what == "dropped" else "taken back")
        )
        return ""

    def clear_all(self, operation):
        """The row's x: every body left out (the dialog then asks for one)."""
        self.excluded = set(self.touched(operation) or [])

    def cleanup(self):
        self.closed = True
        try:
            self._pause(False)
        except Exception as exc:
            warn("%s bodies: %s" % (self.what, exc))
        for view in (self.highlight, self.cut_view):
            if view is not None:
                try:
                    view.clear()
                except Exception:
                    pass
        self.highlight = self.cut_view = None
