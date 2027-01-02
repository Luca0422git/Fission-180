# SPDX-License-Identifier: LGPL-2.1-or-later
"""The selection read-out at the bottom right of the 3D view, as in Fusion: select a face and
it says its area (and the length of its outline), an edge its length (and radius), a corner
its position, a body its volume and area, two things the distance between them and, where
they are not parallel, the angle (book parity report: "Clicking the flat underside shows no
area in the bottom right (Fusion shows 'Area 812.278 mm^2' for a selected face)").

A small label over the corner of the 3D view, never in the way of a click (the mouse goes
through it), in the design's units. It shows while something is selected and no command
dialog is open (a dialog takes the clicks as its picks). Nothing in the design changes. The
texts are properties_core.readout(); this module installs itself when it is loaded.

Selecting is looking: it must never stop the window. A box round a big assembly measured the
exact volume of each (32 s with the window frozen), to say only how many are selected; one body with a free-form
wall took 7 s. So only what is shown is measured, a small piece at a time between which the window lives
(_steps, _go_on), and another click ends it.
"""

import time

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, warn
from . import properties_core as core
from .compat import QtCore, QtWidgets
from .i18n import tfmt, tjoin, tr

NAME = "Fission180SelectionReadout"
MANY = 200  # more things than this selected: only counted
AT_ONCE_S = 0.08  # measured at once, before the first look at the window (most selections: all of it)
SLICE_S = 0.03  # ... then so long at a time
WAIT_MS = 100  # ... and not while a mouse button is held (an orbit)
WAIT = "wait"  # what _steps yields while another program measures
ASK_AFTER_S = 0.4  # two things selected for so long: that program is started
_STATE = {
    "label": None,
    "observer": None,
    "timer": None,
    "rows": [],
    "filter": None,
    "whole": False,  # (measure(): to the end at once)
    "job": None,  # (the generator _steps, its rows once done): a selection still being measured
    "measured": [],  # [((document, body, shape hash), item)], newest first (_body_item)
}


def rows():
    """[(name, text)] the read-out shows now ([] when it is hidden): tests."""
    label = _STATE.get("label")
    try:
        if label is None or not label.isVisible():
            return []
    except RuntimeError:
        return []
    return list(_STATE["rows"])


def text():
    return "   ".join("%s %s" % row for row in rows())


def _unit(doc):
    try:
        from . import browser_core

        return browser_core.doc_length_unit(doc)
    except Exception:
        return "mm"


def _known_body(target, shape):
    """(key, the kept item or None) of a body's solid, measured once per shape: every step
    of a body selected in the timeline is the same body (the Geocache's 14 steps measured it
    28 times, a second or more each since its modeled thread has fewer faces, and the app did
    not answer for over 30 s, 2026-12-18)."""
    from . import shape_id

    try:
        key = (target.Document.Name, target.Name, shape_id.of(shape))
    except Exception:
        return None, None
    for known, item in _STATE["measured"]:
        if known == key:
            return key, dict(item)
    return key, None


def _body_item(target, shape):
    """{"kind": "body", volume, area} of a body's solid."""
    return _to_the_end(_body_steps(target, shape))


def _body_steps(target, shape):
    from . import mass_exact

    key, item = _known_body(target, shape)
    if item is not None:
        return item
    yield from mass_exact.read_ahead(shape)
    item = {"kind": "body", "volume": mass_exact.volume(shape)}
    yield
    item["area"] = mass_exact.area(shape)
    if key is not None:
        _STATE["measured"] = ([(key, item)] + _STATE["measured"])[:8]
    return dict(item)


def _found(obj, short):
    """(what it is: "body", "face", "edge" or "vertex", its shape in design coordinates, the body) of one
    selected thing, or None."""
    from . import bodies, hole_common

    if not short:
        body = bodies.body_of(obj)
        target = body if body is not None else obj
        try:
            shape = bodies.global_shape(target, copy=False)
            if shape.isNull() or not shape.Solids:
                return None
            return "body", shape, target
        except Exception:
            return None
    kind = next((k for k in ("Face", "Edge", "Vertex") if short.startswith(k)), None)
    shape = hole_common.global_shape(obj, short, copy=False) if kind is not None else None
    return (kind.lower(), shape, None) if shape is not None else None


def _numbers(kind, shape, target):
    """The item for properties_core.readout of one thing, or None (a generator, as _steps)."""
    if kind == "body":
        try:
            return (yield from _body_steps(target, shape))
        except Exception:
            return None
    try:
        if kind == "face":
            from . import mass_exact, measure as rules

            # (Measure's own rule: the line where a round side closes on itself is no outline;
            # a shaft of radius 5 and height 10 read 82.832 here and 62.832 in Measure)
            loop = rules.perimeter(shape) if shape.Wires else 0.0

            return {"kind": "face", "area": mass_exact.area(shape), "loop": loop}
        if kind == "edge":
            item = {"kind": "edge", "length": shape.Length}
            if shape.Curve.TypeId == "Part::GeomCircle":
                item["radius"] = float(shape.Curve.Radius)
            return item
        p = shape.Point
        return {"kind": "vertex", "point": (p.x, p.y, p.z)}
    except Exception:
        return None


def _steps(picks, doc):
    """measure(), a piece at a time: yields between two pieces, returns the rows."""
    if len(picks) > MANY:
        return [(tr("Selected"), "%d" % len(picks))]
    unit = _unit(doc)
    found = []
    for obj, short in picks:
        one = _found(obj, short)
        if one is not None:
            found.append(one)
        yield
    if len(found) == 2:
        from . import measure as rules

        # the same answers as the Measure command's
        pair = [rules.Entity("point" if kind == "vertex" else kind, shape=shape) for kind, shape, _t in found]
        told = yield from _apart(pair)
        if told is not None:
            angle = told["angle"] if told["angle"] is not None and told["angle"] > 1e-6 else None
            return core.readout([{"kind": kind} for kind, _s, _t in found], unit, told["distance"], angle)
    kinds = {kind for kind, _s, _t in found}
    items = []
    for kind, shape, target in found:
        # (more things than one: only what is added up is worth measuring)
        if len(found) == 1 or kinds in ({"face"}, {"edge"}):
            item = yield from _numbers(kind, shape, target)
        else:
            item = {"kind": kind}
        if item is not None:
            items.append(item)
        yield
    return core.readout(items, unit)


def _apart(pair):
    """measure.relation of two entities, or None. What takes long is asked of a FreeCAD beside this one, once
    the selection has been left alone for a moment (another click drops the question)."""
    from . import measure as rules, measure_outside

    try:
        if _STATE["whole"] or measure_outside.light(pair):
            return rules.relation(*pair)
        if not measure_outside.possible():
            return None
        end = time.monotonic() + ASK_AFTER_S
        while time.monotonic() < end:
            yield WAIT
        asked = measure_outside.Asked(pair)
        said = busy.aside(tr("Measuring between the two selected"))
        try:
            while not asked.done:
                yield WAIT
            return asked.answer
        finally:
            busy.end(said)
            asked.drop()
    except Exception:
        return None


def _to_the_end(steps):
    _STATE["whole"] = True  # (nobody waits at a window: all of it here)
    try:
        return _all_of(steps)
    finally:
        _STATE["whole"] = False


def _all_of(steps):
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


def measure(picks, doc):
    """[(name, text)] for a selection [(object, short element name), ...]."""
    return _to_the_end(_steps(picks, doc))


def _picks():
    """[(object, short name)] of the selection in the active design."""
    from . import hole_common

    doc = App.ActiveDocument
    if doc is None:
        return None, []
    found = []
    for sel in Gui.Selection.getSelectionEx(doc.Name):
        obj = sel.Object
        names = list(sel.SubElementNames)
        if not names:
            found.append((obj, ""))
            continue
        for name in names:
            found.append(hole_common.resolve(obj, name))
    return doc, found


def _dialog_open():
    try:
        from . import taskui

        # (a dialog that is being built counts: it registers itself before it is on screen,
        # and this is asked from a timer that can fire during its first preview)
        panel = taskui._OPEN.get("dialog")
        if panel is not None and not getattr(panel, "_closed", False):
            return True
        return bool(Gui.Control.activeDialog())
    except Exception:
        return False


def _label():
    label = _STATE.get("label")
    try:
        if label is not None:
            label.objectName()
            return label
    except RuntimeError:
        label = None
    window = Gui.getMainWindow()
    label = QtWidgets.QLabel(window)
    label.setObjectName(NAME)
    label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
    label.setStyleSheet(
        "QLabel#%s { background: rgba(30, 36, 44, 215); color: #e8edf3; border: 1px solid "
        "#55657a; border-radius: 3px; padding: 4px 8px; }" % NAME
    )
    label.hide()
    _STATE["label"] = label
    return label


def _place(label):
    """At the bottom right of the 3D view area, left of the axis cross in its corner."""
    try:
        window = label.parentWidget()
        area = window.centralWidget()
        if area is not None:
            corner = area.mapTo(window, QtCore.QPoint(area.width(), area.height()))
        else:
            corner = QtCore.QPoint(window.width(), window.height())
        label.adjustSize()
        label.move(max(0, corner.x() - label.width() - 84), max(0, corner.y() - label.height() - 8))
    except Exception:
        pass


def update():
    """Show what is selected now (or hide)."""
    _stop()  # (what was measured before is of no use now)
    try:
        if not _dialog_open():
            doc, picks = _picks()
            if doc is not None and picks:
                _STATE["job"] = _steps(picks, doc)
                _go_on(_STATE["job"], AT_ONCE_S)
                return
        _show([])
    except Exception as exc:
        warn("selection read-out: %s" % exc)


def _stop():
    """The selection changed: what is still being measured is of no use."""
    job, _STATE["job"] = _STATE["job"], None
    if job is not None:
        try:
            job.close()  # (_apart drops its question)
        except Exception:  # (this very job is running: it changed the selection. It ends by itself)
            pass


def _go_on(job, seconds=SLICE_S):
    """Measures for a moment; the rest later, once the window had its turn."""
    if job is not _STATE["job"]:
        return  # (something else is selected by now)
    try:
        if seconds != AT_ONCE_S and _button_held():
            QtCore.QTimer.singleShot(WAIT_MS, lambda: _go_on(job))
            return
        end = time.monotonic() + seconds
        pause = 0
        while time.monotonic() < end:
            if next(job) is WAIT:
                pause = WAIT_MS
                break
        _show([], working=True)
        QtCore.QTimer.singleShot(pause, lambda: _go_on(job))
    except StopIteration as done:
        _STATE["job"] = None
        _show(done.value or [])
    except Exception as exc:
        _STATE["job"] = None
        warn("selection read-out: %s" % exc)


def _button_held():
    from . import pointer

    return pointer.buttons() != QtCore.Qt.NoButton


def _show(found, working=False):
    label = _label()
    _STATE["rows"] = found
    if not found and not working:
        label.hide()
        return
    text = tr("Measuring...")
    if found:
        text = tjoin(
            "&nbsp;&nbsp;&nbsp;",
            [tfmt("<b>{name}</b>&nbsp;{value}", name=n, value=core.pretty(t)) for n, t in found],
        )
    if working and label.isVisible() and label.text() == text:
        return
    label.setText(text)
    _place(label)
    label.show()
    label.raise_()


class _Observer:
    """Every slot only schedules the look (nothing is measured inside FreeCAD's callbacks)."""

    def _later(self):
        _stop()
        timer = _STATE.get("timer")
        if timer is not None:
            timer.start()

    def addSelection(self, *args):
        self._later()

    def removeSelection(self, *args):
        self._later()

    def setSelection(self, *args):
        self._later()

    def clearSelection(self, *args):
        self._later()


class _Resized(QtCore.QObject):
    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Resize:
                label = _STATE.get("label")
                if label is not None and label.isVisible():
                    _place(label)
        except Exception:
            pass
        return False


def install():
    if _STATE["observer"] is not None or not App.GuiUp:
        return
    timer = QtCore.QTimer(Gui.getMainWindow())
    timer.setSingleShot(True)
    timer.setInterval(60)
    timer.timeout.connect(update)
    _STATE["timer"] = timer
    _STATE["observer"] = _Observer()
    Gui.Selection.addObserver(_STATE["observer"])
    _STATE["filter"] = _Resized()
    Gui.getMainWindow().installEventFilter(_STATE["filter"])


try:
    install()
except Exception as _exc:  # pragma: no cover - only without a GUI
    warn("selection read-out not installed: %s" % _exc)
