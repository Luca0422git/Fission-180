# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > MODIFY > Sculpt: the brushes in the hand. Press on the clay and drag: Grab, Inflate, Smooth, Flatten or
Pinch, as wide as the ring that lies on the clay under the mouse. Ctrl turns Inflate and Pinch round, Shift
smooths meanwhile, [ and ] make the ring smaller and larger. The dialog stays open: Ctrl+Z takes back the last
stroke, OK keeps them, each as an undo step of its own, Cancel none.

A red ring: the faces there are too wide for it, and nothing happens; Refine Here makes them finer.
The sums are form_brush's (no Qt, unit tested). Spec: docs/fission180/dev/briefs/track-b2.md."""

import math

import FreeCADGui as Gui
import numpy as np

from . import commands, form_brush as core, form_check, form_draft, form_look, form_pick, form_view, hole_common, log, taskui, warn
from . import form_cage as fc
from .compat import QtCore, QtWidgets
from .number_box import WholeBox
from .i18n import tr

WORDS = {
    core.GRAB: tr("Press on the clay and pull it."),
    core.INFLATE: tr("Drag over the clay: it swells. With Ctrl it goes in."),
    core.SMOOTH: tr("Drag over bumps: they even out."),
    core.FLATTEN: tr("Drag over the clay: it goes to the level where you began."),
    core.PINCH: tr("Drag along a line: the clay is drawn to it. With Ctrl it is spread."),
}
_KEPT = {"kind": core.GRAB, "strength": dict(core.STRENGTH)}  # as the person left them
SAMPLES = 24  # places looked at between two mouse moves, at most
RING = 48  # pieces of the ring
STEPS = 15  # undo steps in the design at most (FreeCAD keeps 20): the oldest strokes go together
LOOK_MS = 350  # after the last stroke: whether the form crosses itself


class Sight:
    """What is under the mouse on the surface as it stands now: made once for a stroke, since it is drawn on the
    surface as it was when the button went down."""

    def __init__(self, session):
        look = session.base.look
        picture = look.picture()
        self.tris, self.source, self.points = picture.tris, picture.source, picture.points
        self.camera = session.base.camera()
        self.screen = self.camera.project(self.points)
        self.back = np.linalg.inv(self.camera.matrix)

    def place(self, x, y, deep):
        """The place at a pixel, as deep as `deep`."""
        camera = self.camera
        out = np.array([2 * x / camera.width - 1, 2 * y / camera.height - 1, deep, 1.0]) @ self.back
        return out[:3] / out[3]

    def hit(self, xy):
        """(place, the cage's face, how deep) or None."""
        over, deep = form_pick._depths(self.screen, self.tris, xy)
        if not len(over):
            return None
        i = int(np.argmin(deep))
        return self.place(*xy, float(deep[i])), int(self.source[over[i]]), float(deep[i])


class SculptPanel(taskui.Panel):
    title = tr("Sculpt")
    icon = "form_sculpt"

    def __init__(self, session):
        self.session = session
        commands.hush()  # (an older hint would hang over the dialog)
        super().__init__(session.doc, tr("Sculpt"))
        self.done, self.undone = [], []  # (the visit before, the stroke's name)
        self.stroke = self.sight = self.name = None
        self.lifted, self.deep, self.start = False, 0.0, None
        self.clay = None
        self.spot = None  # the last place that was too coarse
        self.at = None
        self.ring = _Ring(session)
        self.strength_of = dict(_KEPT["strength"])
        self._check = QtCore.QTimer()
        self._check.setSingleShot(True)
        self._check.setInterval(LOOK_MS)
        self._check.timeout.connect(self._look)
        self._build()
        self.finish_layout()
        session.panel = self
        session.base.pick({})
        session.base.hover(None)
        if session.analysis is not None:  # (the clay is in colours: the numbers are said here)
            session.analysis.told = self._told
        self._say("")
        session.redraw()

    # -- the dialog ----------------------------------------------------------------------------------
    def _build(self):
        row = QtWidgets.QWidget()
        line = QtWidgets.QGridLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        self.kinds_group = QtWidgets.QButtonGroup(row)
        self.buttons = {}
        for n, kind in enumerate(core.KINDS):
            button = QtWidgets.QPushButton(kind)
            button.setCheckable(True)
            button.setObjectName("Fission180Sculpt_" + kind.lower())
            button.setToolTip(WORDS[kind])
            button.clicked.connect(lambda _=False, k=kind: self.choose(k))
            self.kinds_group.addButton(button)
            self.buttons[kind] = button
            line.addWidget(button, n // 3, n % 3)
        self.layout.addRow(row)
        self.size = taskui.DistanceField(self._first_size(), "mm", lambda _v: self._ring_again())
        self.size.widget.setObjectName("Fission180Sculpt_size")
        self.size.widget.setToolTip(tr("How wide the ring is ([ and ])"))
        self.layout.addRow(tr("Size"), self.size.widget)
        self.strength = WholeBox()
        self.strength.setObjectName("Fission180Sculpt_strength")
        self.strength.setRange(1, 100)
        self.strength.setSuffix(" %")
        self.strength.valueChanged.connect(lambda *_: self._strength_changed())
        self.layout.addRow(tr("Strength"), self.strength)
        self.finer = QtWidgets.QPushButton(tr("Refine Here"))
        self.finer.setObjectName("Fission180Sculpt_refine")
        self.finer.clicked.connect(lambda *_: self.refine())
        self.layout.addRow(self.finer)
        self.kind = _KEPT["kind"]
        self._light()
        self.strength.setValue(int(round(self.strength_of[self.kind])))
        self._offer(None)

    def _first_size(self):
        """A third of the form, and never too small for its faces."""
        clay = self.clay_now()
        big = float(np.ptp(clay.surface, axis=0).max())
        wide = sorted(clay.wide(f) for f in range(len(clay.cage.faces)))
        return core._up(max(big / 3.0, 2.0 * wide[int(0.9 * (len(wide) - 1))]))

    def choose(self, kind):
        self.kind = _KEPT["kind"] = kind
        self._light()
        self.strength.setValue(int(round(self.strength_of[kind])))
        self._say("")

    def _light(self):
        """The brush in the hand is blue, as a selection box that takes the clicks is."""
        for kind, button in self.buttons.items():
            button.setChecked(kind == self.kind)
            button.setStyleSheet(hole_common.ACTIVE_STYLE if kind == self.kind else "")

    def _strength_changed(self):
        self.strength_of[self.kind] = float(self.strength.value())
        _KEPT["strength"] = dict(self.strength_of)

    def _say(self, text):
        from . import theme

        text = text or WORDS[self.kind]
        self.message.setStyleSheet("color: #ff8a80;" if text.startswith("⚠") else "color: %s;" % theme.TEXT_DIM)
        if self.message.text() != text:
            self.message.setText(text)

    def _told(self, text):
        """What Clay Analysis measured after a stroke."""
        if not self._closed and self.stroke is None:
            self._say(text)

    def _offer(self, spot):
        """Refine Here is there while the last place was too coarse."""
        self.spot = spot
        self.finer.setEnabled(spot is not None)
        self.finer.setToolTip(
            tr("Halves the faces where the ring was red. The shape stays, or nearly.") if spot is not None else
            tr("The faces are fine enough for this brush. The ring turns red where they are not."))  # fmt: skip

    # -- what the session asks -------------------------------------------------------------------------
    def kinds(self):
        return ()  # (nothing is picked while a brush is in the hand)

    def picks(self):
        from .form_ui import nothing

        return nothing()

    def picked(self, found, add, whole=False):
        pass

    def handles_clicks(self):
        return True

    # -- the mouse (form_mouse) ----------------------------------------------------------------------
    def clay_now(self):
        cage, session = self.session.cage, self.session
        if self.clay is None:
            look = session.view.look
            same = look is not None and look.fine is not None and look.cage.faces == cage.faces
            self.clay = core.Clay(cage, look.fine if same else None)
        elif self.clay.cage is not cage:
            self.clay = self.clay.again(cage)
        return self.clay

    def hovered(self, pixel):
        """The ring under the mouse (None: the mouse left the view)."""
        if self.stroke is not None:
            return
        self.at = pixel
        if pixel is None:
            self.ring.hide()
            self.session.redraw()
            return
        found = Sight(self.session).hit(pixel) if self.session.base.look is not None else None
        self._show_ring(found)

    def _ring_again(self):
        if self.at is not None and not self._closed:
            try:
                self.hovered(self.at)
            except Exception as exc:
                warn("Sculpt, the ring: %s" % exc)

    def _show_ring(self, found):
        if found is None or self.size.value() <= 0:
            self.ring.hide()
        else:
            clay = self.clay_now()
            foot = clay.foot(found[0], found[1])
            why = clay.coarse(foot[3], self.size.value())
            self.ring.show(foot[0], self._up(clay, foot), self.size.value() / 2.0, bool(why))
            if why:
                self._say("⚠ " + why)
                self._offer(foot)
            elif self.message.text().startswith("⚠ The faces here"):
                self._say("")
        self.session.redraw()

    @staticmethod
    def _up(clay, foot):
        a, b, c = clay.surface[foot[1]]
        up = np.cross(b - a, c - a)
        size = np.linalg.norm(up)
        return up / size if size > 0 else np.array([0.0, 0.0, 1.0])

    def pressed(self, pixel, modifiers):
        """The button went down. Always True: no box is drawn while a brush is in the hand."""
        self.stroke = None
        if self._closed or self.session.base.look is None:
            return True
        self.sight = Sight(self.session)
        found = self.sight.hit(pixel)
        if found is None:
            return True
        kind, turned = self.kind, bool(modifiers & QtCore.Qt.ControlModifier)
        strength = float(self.strength.value())
        if modifiers & QtCore.Qt.ShiftModifier and kind != core.SMOOTH:
            kind, strength, turned = core.SMOOTH, self.strength_of[core.SMOOTH], False
        clay = self.clay_now()
        foot = clay.foot(found[0], found[1])
        try:
            self.stroke = core.Stroke(clay, kind, self.size.value(), strength, foot, turned)
        except fc.FormError as exc:
            self._say("⚠ %s" % str(exc))
            if self.size.value() > 0 and clay.coarse(foot[3], self.size.value()):
                self._offer(foot)
            return True
        self._check.stop()
        self.name, self.lifted, self.deep, self.start = kind, False, found[2], pixel
        self.at = pixel
        self._draw()
        return True

    def dragging(self):
        return self.stroke is not None

    def dragged(self, pixel):
        stroke = self.stroke
        if stroke is None:
            return
        if stroke.kind == core.GRAB:
            way = self.sight.place(*pixel, self.deep) - self.sight.place(*self.start, self.deep)
            stroke.pull(way)
            self.ring.show(stroke.held[0] + stroke.strength * way, None, stroke.radius, False)
        else:
            self._draw_on(stroke, pixel)
        self.at = pixel
        self._draw()

    def _draw_on(self, stroke, pixel):
        """The line goes on to the pixel, over what lies between; where the mouse leaves the clay the brush is
        lifted."""
        (x0, y0), (x1, y1) = self.at, pixel
        long, foot = math.hypot(x1 - x0, y1 - y0), None
        a, b = self.sight.place(x0, y0, self.deep), self.sight.place(x1, y1, self.deep)
        many = int(min(SAMPLES, max(1, math.ceil(float(np.linalg.norm(b - a)) / (core.STEP * stroke.radius)))))
        clay = stroke.clay
        for k in range(1, many + 1) if long > 0 else ():
            found = self.sight.hit((x0 + (x1 - x0) * k / many, y0 + (y1 - y0) * k / many))
            if found is None:
                self.lifted = True
                continue
            foot, self.deep = clay.foot(found[0], found[1]), found[2]
            why = clay.coarse(foot[3], 2 * stroke.radius)
            if why:
                self._say("⚠ " + why)
                self._offer(foot)
                self.lifted = True
                continue
            stroke.to(foot, self.lifted, k == many)
            self.lifted = False
        stroke.finish()
        if foot is not None:
            self.ring.show(foot[0], self._up(clay, foot), stroke.radius, self.lifted)

    def _draw(self):
        """The clay as the stroke has it, in the picture only."""
        self.session.view.move(self.stroke.points)
        self.session.redraw()

    def released(self, pixel):
        """The button went up: the stroke is one step of the dialog's own Undo."""
        stroke, self.stroke, self.sight = self.stroke, None, None
        if stroke is None:
            return
        try:
            cage = stroke.cage()
        except fc.FormError as exc:
            self._say("⚠ %s" % str(exc))
            self.session.show()
            return
        if cage is self.session.cage:
            return
        self._keep(cage, self.name)
        self._check.start()
        self.hovered(pixel)

    def dropped(self):
        """The mouse was taken away in the middle of a stroke: it does not count."""
        if self.stroke is not None:
            self.stroke = self.sight = None
            self.session.show()

    def key(self, text):
        """[ and ]: the ring smaller, larger. True: used up."""
        if text not in ("[", "]"):
            return False
        size = self.size.value() * (1.15 if text == "]" else 1 / 1.15)
        self.size.set_value(float("%.3g" % size))
        self._ring_again()
        return True

    # -- the cage ---------------------------------------------------------------------------------------
    def _keep(self, cage, name):
        session = self.session
        self.done.append((session.visit, name))
        self.undone = []
        session.visit = session.visit.with_cage(cage, form_draft.next_name(session.draft))
        session.show()

    def refine(self):
        """Refine Here."""
        if self.spot is None or self._closed:
            return
        try:
            place = self.spot[0]
            cage, said = core.refine(self.session.cage, place, self.size.value())
            wrong = cage.problems()
            if wrong:
                raise fc.FormError(wrong[0])
        except fc.FormError as exc:
            self._say("⚠ %s" % str(exc))
            return
        except Exception as exc:
            warn("Sculpt, Refine Here: %s" % exc)
            return
        if cage is not self.session.cage:
            self._keep(cage, "Refine Here")  # no-tr
        self._offer(None)
        self._say(said)
        self._ring_again()

    def _look(self):
        """A moment after a stroke: does the form cross itself?"""
        if self._closed or self.stroke is not None:
            return
        try:
            text = form_check.note(self.session.cage)
        except Exception as exc:
            log("Sculpt: not looked for crossings: %s" % exc)
            return
        if text:
            self._say("⚠ " + text + " " + tr("Ctrl+Z takes the stroke back."))

    # -- undo inside, and the end ---------------------------------------------------------------------------
    def undo_inside(self):
        return self._go(self.done, self.undone)

    def redo_inside(self):
        return self._go(self.undone, self.done)

    def _go(self, out_of, into):
        if not out_of or self.stroke is not None:
            return bool(out_of)
        visit, name = out_of.pop()
        into.append((self.session.visit, name))
        self.session.visit = visit
        self.session.show()
        self._say("")
        self._ring_again()
        return True

    def _recompute(self):
        pass  # (nothing in the design follows)

    def accept(self):
        """Every stroke becomes an undo step of the design."""
        from . import transactions

        self.dropped()
        session, doc = self.session, self.doc
        if self.done and form_draft.of(doc) is not None:
            visits = [visit for visit, _name in self.done[1:]] + [session.visit]
            names = [name for _visit, name in self.done]
            more = max(0, len(visits) - STEPS)
            if more:
                visits, names = visits[more:], ["Sculpt"] + names[more + 1:]
            transactions.close(doc, abort=True)
            for n, (visit, name) in enumerate(zip(visits, names)):
                doc.openTransaction(name if name in ("Sculpt", "Refine Here") else "Sculpt: %s" % name)  # no-tr
                session.visit = visit
                session.keep(visit.cage)
                if n < len(visits) - 1:
                    transactions.close(doc)
        return super().accept()

    def reject(self):
        self.stroke = None
        draft = form_draft.of(self.doc)
        if draft is not None:
            self.session.visit = form_draft.visit_of(draft)
        return super().reject()

    def cleanup(self):
        super().cleanup()
        self._check.stop()
        self.ring.remove()
        session = self.session
        if session.analysis is not None:
            session.analysis.told = None
        if session.panel is self:
            session.panel = None
            if session.view is not None and form_draft.of(self.doc) is not None:
                session.show()

    def gone(self):
        self._timer.stop()
        self.cleanup()
        self._close()


class _Ring:
    """The brush's ring on the clay; red where the faces are too wide for it."""

    def __init__(self, session):
        from pivy import coin

        self.root, self.up = session.view.root, np.array([0.0, 0.0, 1.0])
        self.coords = coin.SoCoordinate3()
        self.node = coin.SoSwitch()
        part = coin.SoSeparator()
        self.lines = form_view._Lines(coin, part, self.coords, form_view.HOVER, 2.2)
        front = coin.SoDepthBuffer()  # (seen also where the clay stands over it)
        front.test.setValue(False)
        self.lines.node.replaceChild(0, front)
        self.node.addChild(part)
        self.node.whichChild.setValue(coin.SO_SWITCH_NONE)
        self.none, self.all = coin.SO_SWITCH_NONE, coin.SO_SWITCH_ALL
        self.root.addChild(self.node)
        turn = np.arange(RING) * 2 * math.pi / RING
        self.circle = np.stack([np.cos(turn), np.sin(turn)], 1)
        form_view._put(self.coords.point, np.zeros((RING, 3)))
        self.lines.show(np.r_[np.arange(RING), 0, -1])

    def show(self, place, up, radius, red):
        """up: the way the clay looks there (None: as before)."""
        from .form_edit import axes_from

        self.up = self.up if up is None else up
        axes = axes_from(self.up)
        form_view._put(self.coords.point, place + radius * self.circle @ axes[:2])
        self.lines.colour.rgb.setValue(*(form_view.WRONG if red else form_view.HOVER))
        self.node.whichChild.setValue(self.all)

    def shown(self):
        return self.node.whichChild.getValue() != self.none

    def hide(self):
        self.node.whichChild.setValue(self.none)

    def remove(self):
        try:
            self.root.removeChild(self.node)
        except Exception as exc:
            log("Sculpt: the ring could not be taken away: %s" % exc)


def start(session):
    if session is None or not commands.finish_open_dialog():
        return None
    if not session.cage.faces:
        commands.tell(tr("The form is empty: make a body first (CREATE > Box, Cylinder...)."))
        return None
    if session.view.mode == form_look.BOX:
        session.set_mode(form_look.SMOOTH)  # (a brush works on the smooth clay)
    panel = SculptPanel(session)
    Gui.Control.showDialog(panel)
    return panel
