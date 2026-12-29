# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact in a big design, found out while nobody waits for it.

The first drag with contact on has to read every part it may meet as triangles, and to find out which
parts are drawn into each other where they stand. In a big assembly that took half a minute, with the
part far behind the pointer. It is the same work whenever it is done: so it is done here, a moment at a
time, from when contact is switched on (or a design with contact on is opened) and again for whatever
changed since. A drag that comes before the end finds what is ready and does the rest itself.

Nothing is decided here. What is found is kept with the parts (contact._Solid: `net`, `ready`), and
Watcher.sort_out takes it instead of working it out, only for parts that stand to each other exactly
as they did here.

steps(doc) is the work (no window needed); the rest is when to do it: not while a mouse button is held,
a dialog or a sketch is open, components or the view move, the headset shows the design or anything else is at work.
"""

import sys
import time

import FreeCAD as App

from . import change_log, contact, doc_epoch, joints, warn

SLICE_S = 0.03  # so long at a time ...
PAUSE_MS = 20  # ... and so long the window has for itself in between ...
WAIT_MS = 150  # ... more while the pointer moves or something else is going on
LOOK_MS = 2000  # all is ready: how often it is asked whether anything changed since
_STATE = {"timer": None, "job": None, "at": None, "done": None, "looks": None, "said": None}


def _bodies(doc):
    """{part: what it is held to by rigid joints, or the ground}: such parts never move against each other."""
    ground, up = object(), {}

    def find(x):
        while x in up:
            x = up[x]
        return x

    def join(a, b):
        a, b = find(a), find(b)
        if a is not b and a != b:
            up[a] = b

    for g in joints.grounds(doc):
        if g.ObjectToGround is not None:
            join(g.ObjectToGround.Name, ground)
    for link in joints.active_links(doc):
        if joints.fusion_type(link) == "rigid":
            join(joints.part1(link).Name, joints.part2(link).Name)
    return {p.Name: find(p.Name) for p in joints.parts(doc)}


def steps(doc):
    """What the drags of a design will ask, found out piece by piece (a generator)."""
    from . import contact_mesh

    pairs = contact.pairs_between(doc, _bodies(doc))
    for part in {p.Name: p for pair in pairs for p in pair}.values():
        contact._solid(part)
        yield
    watch = contact.Watcher(pairs)
    if not watch.later:
        return  # (a small design is measured exactly, and at once)
    for one, other in list(watch.unsure.values()):
        a, b = watch.solids[one.Name], watch.solids[other.Name]
        if a.empty or b.empty:
            continue
        seen = watch.stand(a, b)
        if a.known_from(b, seen) is not None or a.ready_from(b, seen) is not None:
            continue
        yield from a.reading()
        yield from b.reading()
        deep = yield from contact_mesh.crossing(a.net(), b.net(), seen)
        spots = None
        if not deep:
            spots = (yield from contact_mesh.looking([(a.net(), b.net(), seen)], contact.NEAR_NET))[0]
        a.ready[b] = (seen, deep, spots)
        yield
    for solid in watch.solids.values():  # (what comes near only on the way)
        if not solid.empty:
            yield from solid.reading()
            solid.skin()
            yield


# -- when -----------------------------------------------------------------------------------------
def wake(*_doc):
    """Contact was switched on, a design was opened, something was pasted or a drag ended: look soon."""
    if not App.GuiUp:
        return
    try:
        from .compat import QtCore

        timer = _STATE["timer"]
        if timer is None:
            timer = _STATE["timer"] = QtCore.QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(_tick)
        if not timer.isActive():
            timer.start(WAIT_MS)
    except Exception as exc:
        warn("contact, read ahead: %s" % exc)


def _on():
    """Some open design has contact on."""
    return any(joints.contact_mode(doc) != "off" for doc in App.listDocuments().values())


def _in_the_way(doc):
    import FreeCADGui as Gui

    from . import busy, pointer
    from .compat import QtCore

    headset = sys.modules.get("%s.vr_view" % __package__)  # (loaded with the first look through one)

    shown = Gui.getDocument(doc.Name)
    return (
        pointer.buttons() != QtCore.Qt.NoButton
        or doc_epoch.moving()
        or (headset is not None and headset.running())  # (a picture of 13 ms has no moment to spare)
        or bool(Gui.Control.activeDialog())
        or doc.Recomputing
        or (shown is not None and shown.getInEdit() is not None)
        or bool(busy.jobs())
    )


def _tick():
    pause = LOOK_MS
    try:
        if not _on():
            _drop()
            _STATE["done"] = None
            return  # (nothing runs any more: wake)
        doc = App.ActiveDocument
        if doc is not None and joints.contact_mode(doc) != "off":
            pause = LOOK_MS if _in_the_way(doc) else _work(doc)
    except Exception as exc:  # (not again until the design changes: a drag says what is wrong)
        _STATE["job"], _STATE["done"] = None, _STATE["at"]
        if str(exc) != _STATE["said"]:
            _STATE["said"] = str(exc)
            warn("contact, read ahead: %s" % exc)
    _STATE["timer"].start(pause)


def _work(doc):
    """Goes on for a moment. How long to wait then (ms)."""
    from .compat import QtGui

    at = doc.Name, change_log.number(doc, errors=False, eyes=False)
    if at[1] is None or at == _STATE["done"]:
        return LOOK_MS
    looks = QtGui.QCursor.pos(), _camera(doc)
    still, _STATE["looks"] = looks == _STATE["looks"], looks
    if not still:  # (the pointer goes somewhere, or the view still turns after a click on the ViewCube)
        return WAIT_MS
    if at != _STATE["at"]:  # (it just changed: once it stays as it is)
        _drop()
        _STATE["at"] = at
        return WAIT_MS
    if _STATE["job"] is None:
        _STATE["job"] = steps(doc)
    end = time.perf_counter() + SLICE_S
    try:
        while time.perf_counter() < end:
            next(_STATE["job"])
    except StopIteration:
        _STATE["job"], _STATE["done"] = None, at
        return LOOK_MS
    return PAUSE_MS


def _camera(doc):
    """Where the design is looked at from."""
    import FreeCADGui as Gui

    try:
        camera = Gui.getDocument(doc.Name).ActiveView.getCameraNode()
        zoom = camera.height.getValue() if hasattr(camera, "height") else 0.0  # (no perspective)
        return camera.position.getValue().getValue(), camera.orientation.getValue().getValue(), zoom
    except Exception:  # (another kind of window: a drawing)
        return None


def _drop():
    job, _STATE["job"] = _STATE["job"], None
    if job is not None:
        job.close()


def install():
    from . import doc_opened

    doc_opened.on_opened(wake)
    doc_opened.on_copied(wake)


try:
    if App.GuiUp:
        install()
except Exception as _exc:  # never let an import fail the drags
    warn("contact, read ahead: %s" % _exc)
