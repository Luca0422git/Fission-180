# SPDX-License-Identifier: LGPL-2.1-or-later
"""Resize a construction plane by dragging its edges, as in Fusion (its July 2026 update made
construction planes resizable: research/fusion-surface.md, B-JUL26).

A construction plane selected on its own (one plane and nothing else, no command and no sketch
open) shows four blue arrows, one at the middle of each edge of its square, pointing out.
Dragging one moves that edge while the opposite edge stays (the plane keeps at least
MIN_SIDE across); letting go keeps the size, one undo step "Resize Plane", saved with the
design (plane_size.SIZE_PROP). Only the drawing changes: the plane is the same endless plane.
The plane stays selected after the drag (the press may have landed beside it).

Where the arrows go (sides(), plain Python, unit tested) is worked out from the square in the
plane's own frame; handles3d.LinearHandle draws and drags them.

    plane_resize.install()   follow the selection (once)
    plane_resize.current()   the grips shown now, or None (tests)
"""


MIN_SIDE = 1.0  # mm
SIDES = ("x1", "x0", "y1", "y0")  # the edge each grip moves: right, left, top, bottom


def sides(box):
    """For each side of the square `box` (x0, x1, y0, y1): (local origin (x, y), local
    direction (x, y), value): the grip stands at origin + direction * value, the middle of
    that edge, pointing out."""
    x0, x1, y0, y1 = box
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return {
        "x1": ((cx, cy), (1.0, 0.0), x1 - cx),
        "x0": ((cx, cy), (-1.0, 0.0), cx - x0),
        "y1": ((cx, cy), (0.0, 1.0), y1 - cy),
        "y0": ((cx, cy), (0.0, -1.0), cy - y0),
    }


def moved(box, side, value, min_side=MIN_SIDE):
    """The square `box` with edge `side` dragged to `value` (the grip's distance from the
    middle it was placed at, sides()); the opposite edge stays and the square keeps at least
    `min_side` across."""
    x0, x1, y0, y1 = (float(v) for v in box)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    value = float(value)
    if side == "x1":
        x1 = max(cx + value, x0 + min_side)
    elif side == "x0":
        x0 = min(cx - value, x1 - min_side)
    elif side == "y1":
        y1 = max(cy + value, y0 + min_side)
    elif side == "y0":
        y0 = min(cy - value, y1 - min_side)
    return x0, x1, y0, y1


# -- FreeCAD ----------------------------------------------------------------------------------
_state = {"grips": None, "observer": None, "scheduled": False}


def current():
    grips = _state["grips"]
    return grips if grips is not None and grips.alive() else None


def _box_of(datum):
    from . import plane_size

    return plane_size.wanted(datum) or plane_size.drawn(datum)


class Grips:
    """The four arrows of one selected plane."""

    def __init__(self, datum):
        import FreeCADGui as Gui

        self.datum = datum
        self.doc_name = datum.Document.Name
        self.name = datum.Name
        self.view = Gui.ActiveDocument.ActiveView
        self.handles = {}
        self.box = _box_of(datum)
        self.live = None
        self.resized = 0  # drags kept (tests)
        self._place()

    def alive(self):
        try:
            import FreeCAD as App

            doc = App.listDocuments().get(self.doc_name)
            return doc is not None and doc.getObject(self.name) is self.datum
        except Exception:
            return False

    def busy(self):
        return any(h.busy() for h in self.handles.values())

    def _global(self, local, direction):
        import FreeCAD as App

        place = self.datum.getGlobalPlacement()
        origin = place.multVec(App.Vector(local[0], local[1], 0))
        along = place.Rotation.multVec(App.Vector(direction[0], direction[1], 0))
        return origin, along

    def _place(self):
        from . import handles3d

        self._drop_handles()
        if self.box is None:
            return
        for side, (origin, direction, value) in sides(self.box).items():
            start, along = self._global(origin, direction)
            self.handles[side] = handles3d.LinearHandle(
                start,
                along,
                value,
                1.0,
                on_drag=lambda v, s=side: self._dragged(s, v),
                on_release=lambda v, s=side: self._released(s, v),
                view=self.view,
            )

    def refit(self):
        """The plane was drawn again (moved, undone, opened): the arrows follow its square."""
        if self.busy():
            return
        box = _box_of(self.datum)
        if box is None or box == self.box:
            return
        self.box = box
        self._place()

    def _dragged(self, side, value):
        try:
            from . import plane_size

            self.live = moved(self.box, side, value)
            plane_size.draw(self.datum, self.live)
        except Exception as exc:
            from . import warn

            warn("Resize Plane: %s" % exc)

    def _released(self, side, value):
        try:
            from . import plane_size

            box = moved(self.box, side, value)
            self.live = None
            if box != self.box:
                from . import transactions

                doc = self.datum.Document
                doc.openTransaction("Resize Plane")  # no-tr
                try:
                    plane_size.store(self.datum, box)
                finally:
                    transactions.close(doc)
                self.resized += 1
                plane_size.draw(self.datum, box)
                from . import log

                size = (self.datum.Label, box[1] - box[0], box[3] - box[2])
                log("Resize Plane: %s is %.1f x %.1f mm" % size)
            self.box = box
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, self._after_release)
        except Exception as exc:
            from . import warn

            warn("Resize Plane: %s" % exc)

    def _after_release(self):
        """The arrows go to the new square; the plane stays selected (the press may have
        landed beside it, and FreeCAD then cleared the selection)."""
        try:
            if not self.alive():
                return
            self._place()
            import FreeCADGui as Gui

            if not Gui.Selection.isSelected(self.datum):
                Gui.Selection.clearSelection()
                Gui.Selection.addSelection(self.datum)
        except Exception as exc:
            from . import warn

            warn("Resize Plane: %s" % exc)

    def _drop_handles(self):
        for handle in self.handles.values():
            try:
                handle.remove()
            except Exception:
                pass
        self.handles = {}

    def remove(self):
        self._drop_handles()


def _selected_plane():
    """The one construction plane selected, alone, while nothing else is going on; or None."""
    import FreeCADGui as Gui

    gdoc = Gui.ActiveDocument
    if gdoc is None or gdoc.getInEdit() is not None:
        return None
    if Gui.Control.activeDialog():
        return None
    entries = Gui.Selection.getSelectionEx()
    if len(entries) != 1:
        return None
    entry = entries[0]
    obj = entry.Object
    for name in entry.SubElementNames:
        # a whole plane (FreeCAD may name it by its path: "Plane"), never a face or edge
        if str(name).rsplit(".", 1)[-1].startswith(("Face", "Edge", "Vertex")):
            return None
    if getattr(obj, "TypeId", "") != "PartDesign::Plane":
        return None
    if getattr(obj, "ResizeMode", "Automatic") != "Automatic":
        return None  # a size typed in FreeCAD's properties
    vobj = obj.ViewObject
    if vobj is None or not vobj.Visibility:
        return None
    return obj


def _refresh():
    _state["scheduled"] = False
    try:
        grips = _state["grips"]
        if grips is not None and grips.alive() and grips.busy():
            _schedule(BUSY_MS)  # a drag owns the mouse (or just did): look once it is over
            return
        plane = _selected_plane()
        if grips is not None and (not grips.alive() or grips.datum is not plane):
            grips.remove()
            _state["grips"] = grips = None
        if plane is not None and grips is None:
            _state["grips"] = Grips(plane)
    except Exception as exc:
        from . import warn

        warn("Resize Plane: %s" % exc)


BUSY_MS = 100  # a look again while a grip was just used (handles3d: busy 0.6 s after)


def _schedule(delay=0):
    try:
        if _state["scheduled"]:
            return
        _state["scheduled"] = True
        from .compat import QtCore

        QtCore.QTimer.singleShot(int(delay), _refresh)
    except Exception:
        _state["scheduled"] = False


class _SelectionWatch:
    """FreeCAD's selection observer: every change is looked at a moment later."""

    def addSelection(self, *_args):
        _schedule()

    def removeSelection(self, *_args):
        _schedule()

    def setSelection(self, *_args):
        _schedule()

    def clearSelection(self, *_args):
        _schedule()


def _refit(doc):
    grips = current()
    if grips is not None and grips.doc_name == doc.Name:
        grips.refit()


def install():
    """Show the arrows on a selected construction plane (once). Never raises."""
    try:
        import FreeCAD as App

        if _state["observer"] is not None or not App.GuiUp:
            return
        import FreeCADGui as Gui

        from . import plane_size

        _state["observer"] = _SelectionWatch()
        Gui.Selection.addObserver(_state["observer"])
        plane_size.AFTER_FIT.append(_refit)
    except Exception as exc:
        from . import warn

        warn("Resize Plane: %s" % exc)
