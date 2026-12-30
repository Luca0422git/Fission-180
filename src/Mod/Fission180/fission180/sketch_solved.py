# SPDX-License-Identifier: LGPL-2.1-or-later
"""sketch.solve(), without solving a big sketch again when nothing changed since the last time.

One solve of 1000 curves takes FreeCAD about a second (it works out the freedom of the whole sketch
each time), and a dimension placed or a line trimmed asked for three to six: before the change, after
it, and once more to be sure. Many of those were the same question about the same sketch.

solve(sketch) remembers its answer when the solver left every curve (to 1e-11 mm) and constraint as
they were, and
gives it again as long as no property of the sketch changed since (an observer counts the changes,
undo and FreeCAD's own commands too). The same input gives the same answer and leaves the sketch the
same, so nothing is decided differently: only the waiting goes. A sketch below BIG curves is solved
as always (asking costs more than it saves).
"""

import contextlib
import io
import zipfile

BIG = 100  # curves
STILL = 1e-11  # mm: a solve moves the last digit of a number that is not round (a dragged corner)
WATCHED = ("Geometry", "Constraints", "ExternalGeo", "ExternalGeometry", "ExternalTypes")

_changes = {}  # (document, sketch) -> how often it changed
_known = {}  # (document, sketch) -> (changes, code) of a solve that changed nothing
_state = {"observer": None, "solved": 0, "spared": 0}


class _Observer:

    slotChangedObjectProperties = WATCHED

    def slotChangedObject(self, obj, prop):
        if prop in WATCHED:
            key = _key(obj)
            if key in _changes:
                _changes[key] += 1

    def slotDeletedObject(self, obj):
        forget(obj)

    def slotDeletedDocument(self, doc):
        for key in [k for k in _changes if k[0] == doc.Name]:
            _changes.pop(key, None)
            _known.pop(key, None)


def _key(sketch):
    return sketch.Document.Name, sketch.Name


def forget(sketch):
    """Nothing is known of this sketch any more: the next solve is a real one."""
    try:
        key = _key(sketch)
    except Exception:
        return
    _changes.pop(key, None)
    _known.pop(key, None)


def add(sketch, constraint):
    """sketch.addConstraint(constraint), its index. One given alone is solved and looked over again by
    FreeCAD on the spot (as much as two solves), one in a list is not: the caller solves."""
    return sketch.addConstraint([constraint])[0]


def take_out(sketch, indices):
    """The constraints `indices` go, all at once and without the solve FreeCAD makes after each in an
    open sketch (four for a rectangle's corners held a moment): the caller solves."""
    indices = sorted(set(indices))
    if indices:
        sketch.delConstraints(indices, False, True)


@contextlib.contextmanager
def only_looks(sketch):
    """In this block only how constraints are shown changes (hidden, where a label stands), which no
    solve depends on: what is known of the sketch before it is known after it."""
    key = _key(sketch)
    known, was = _known.get(key), _changes.get(key)
    try:
        yield
    finally:
        if known is not None and known[0] == was and key in _changes:
            _known[key] = (_changes[key], known[1])


def _content(sketch):
    # (FreeCAD's dump is a zip file with the time in it: compared as it is, every solve that took longer
    # than the two seconds that clock ticks in had changed the constraints, those of a big sketch above all)
    with zipfile.ZipFile(io.BytesIO(bytes(sketch.dumpPropertyContent("Constraints", Compression=0)))) as z:
        return [z.read(name) for name in sorted(z.namelist())], sketch.Geometry


def _same(a, b):
    """Two _content()s: the constraints to the letter, every curve within STILL."""
    from .sketch_geometry import same_curve

    return (
        a[0] == b[0]
        and len(a[1]) == len(b[1])
        and all(same_curve(p, q, STILL) for p, q in zip(a[1], b[1]))
    )


def solve(sketch):
    """sketch.solve()'s code. Its DoF, conflicting and redundant constraints are those of the
    sketch as it is, as after any solve."""
    if sketch.GeometryCount < BIG:
        return sketch.solve()
    try:
        if _state["observer"] is None:
            import FreeCAD as App  # (here: what plans without FreeCAD imports this file too)

            _state["observer"] = _Observer()
            App.addDocumentObserver(_state["observer"])
        key = _key(sketch)
        known = _known.pop(key, None)
        now = _changes.setdefault(key, 0)
        if known is not None and known[0] == now:
            _known[key] = known
            _state["spared"] += 1
            return known[1]
        before = _content(sketch)
    except Exception:
        return sketch.solve()
    code = sketch.solve()
    _state["solved"] += 1
    try:
        if _same(before, _content(sketch)):
            _known[key] = (_changes.get(key, 0), code)
    except Exception:
        pass
    return code
