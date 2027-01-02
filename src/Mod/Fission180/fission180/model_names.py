# SPDX-License-Identifier: LGPL-2.1-or-later
"""The d-names of every size of a design's steps (an Extrude's distance d7, a fillet's radius
d8, a pattern's quantity d9...), as Fusion names its model parameters, and renaming a model
parameter in Change Parameters.

A sketch's dimensions keep theirs in sketch_dimension_names. A step's sizes keep theirs in
the same hidden property on the object that holds the size ({its path: its name}, the
object a Change Parameters row names: an offset plane's helper, a coil's feature). Every new
number is the next of the whole design, shared with the sketch dimensions: one more than
every number in use and every number of a deleted parameter (sketch_dimension_names.COUNTER,
in the design's Meta, raised by watch() as objects are deleted), so no number is given
twice, nor again once its parameter is gone.

- keep_all() writes the names of the sizes that have none yet, in the timeline's order. It
  runs when a design is opened or made active (parameters._Opened: an older design gets its
  numbers then, and is not marked as changed for it), after each finished undo step
  (watch(): a new Extrude gets its numbers as it is made), when Change Parameters opens and
  before a model parameter is renamed.
- Until then a size shows the number it will be kept under (names(): the next ones after
  the highest in use), so the list never shows a size without a name.
- rename() gives a model parameter another name (Fusion: type over it in Change Parameters).
  Formulas hold where the value is (Pad.Length, Sketch.Constraints[5]), not its name, so
  every formula that uses it shows the new name at once.

Never raises from keep_all / watch; rename() raises ParameterError with the reason.
"""

import contextlib

from . import change_log, doc_opened
from . import sketch_dimension_names as sdn
from .i18n import tr

PROP = sdn.PROP
# Designs whose names are not kept for now: a test makes a design as a version before this
# one saved it (none kept), and saving activates the design (parameters._Opened keeps then).
HOLD = set()


def stored(obj):
    """{path: name} kept on `obj` ({} when none)."""
    try:
        if PROP in obj.PropertiesList:
            return dict(getattr(obj, PROP))
    except Exception:
        pass
    return {}


def names(doc, rows=None, sketch_names=None, used=None):
    """({(object name, path): name} of every step size, [(object name, path)] of the ones
    not kept yet). `rows`: parameters.feature_rows(doc); `sketch_names`: sketch_dimension_names
    .doc_names(doc) (both worked out when not given); `used`: the names given in the design, in
    place of sketch_names."""
    from . import parameters

    if rows is None:
        rows = parameters.feature_rows(doc)
    if used is None:
        if sketch_names is None:
            sketch_names = sdn.doc_names(doc)
        used = set()
        for found in sketch_names.values():
            used.update(found.values())
        for sketch in sdn._sketches(doc):  # (with the names of its deleted dimensions)
            used.update((sdn._stored(sketch) or {}).values())
    kept = {}
    for row in rows:
        if row["object"] not in kept:
            obj = doc.getObject(row["object"])
            kept[row["object"]] = stored(obj) if obj is not None else {}
    for found in kept.values():
        used.update(found.values())
    top = max([sdn.counter(doc)] + [sdn._number(n) for n in used])
    used |= sdn._reserved(doc)  # (a user parameter's name is not given to a model one)
    out, new = {}, []
    for row in rows:
        key = (row["object"], row["path"])
        if key in out:
            continue
        name = kept[row["object"]].get(row["path"])
        if not name:
            top += 1
            while "d%d" % top in used:
                top += 1
            name = "d%d" % top
            used.add(name)
            new.append(key)
        out[key] = name
    return out, new


_LOOKED = change_log.Kept(errors=False, shapes=False)  # the objects keep_all found, or made, named
_GIVEN = change_log.Kept(errors=False, shapes=False)  # {object: (the names kept on it, those the person gave)}


def _given(doc, objs=None):
    """What _GIVEN holds of every object that has a name (of `objs`), read again where something changed."""
    kept = _GIVEN.values(doc)
    for obj in doc.Objects if objs is None else objs:
        if obj.Name in kept:
            continue
        own = ()
        if obj.TypeId.startswith("Sketcher::SketchObject"):
            own = tuple(c.Name for c in obj.Constraints if c.Name and c.Type in sdn.DIMENSION_TYPES)
        kept[obj.Name] = (tuple(stored(obj).values()), own)
    return kept


def _all_named(doc, rows):
    """Whether each size of `rows` (parameters.feature_rows) has a name kept, on the object the row names."""
    kept = {name: stored(doc.getObject(name)) for name in {row["object"] for row in rows}}
    return all(kept[row["object"]].get(row["path"]) for row in rows)


def _nameless(doc, objs):
    """(the sketches among `objs` with a dimension that has no name kept, the sizes of the others
    (parameters.feature_rows), whether one of those has none)."""
    from . import parameters

    sketches = [o for o in objs if o.TypeId.startswith("Sketcher::SketchObject")]
    sketches = [o for o in sketches if sdn._stored(o) is None or sdn._all_kept(o) is None]
    rows = parameters.feature_rows(doc, objs)
    return sketches, rows, not _all_named(doc, rows)


FEW = 5  # objects at a time


def ahead(doc):
    """keep_all's look at all of a design that was just opened, a few objects at a time while nobody waits for it
    (ahead.py). What has a size without a name yet is left to keep_all."""
    names_of = [o.Name for o in doc.Objects]
    for i in range(0, len(names_of), FEW):
        yield
        if doc.Name in HOLD:
            return
        objs = [o for o in map(doc.getObject, names_of[i : i + FEW]) if o is not None]
        _given(doc, objs)
        due = _LOOKED.due(doc, objs)
        sketches, _rows, some = _nameless(doc, due)
        if sketches or some:
            _LOOKED.forget(doc.Name, [o.Name for o in due])


_WAITING = set()  # designs just opened whose names are not looked through yet


def _on_the_screen(doc):
    if doc.Name in _WAITING:
        keep_all(doc)


def keep_all(doc, opening=False):
    """Keep the names of every sketch dimension and step size that has none kept yet (see
    the module's text). `opening`: the design was just opened: a sketch never kept keeps the
    names it showed (sketch_dimension_names). It is done once the design is on the screen then, or when
    somebody asks for it before that. The design is not marked as changed by it.
    Returns how many objects were written. Never raises."""
    try:
        if doc.Name in HOLD:
            return 0
        if opening and doc_opened.to_come(doc):
            _WAITING.add(doc.Name)
            doc_opened.on_shown(_on_the_screen)
            return 0
        opening = opening or doc.Name in _WAITING
        _WAITING.discard(doc.Name)
        gdoc = sdn._gui_doc(doc)
        was = bool(gdoc.Modified) if gdoc is not None else True
        written = 0
        # (only what changed since the last look can have got a size without a name: it runs after
        # every step made, 0.6 s in a large design, 2026-12-28)
        sketches, rows, some = _nameless(doc, _LOOKED.due(doc, doc.Objects))
        if not sketches and not some:
            return 0  # (every size has its name, as after most steps: the names of the design are not read)
        # the highest number in use, worked out once (each sketch's keep would look at all)
        top = sdn.counter(doc)
        for kept, _own in _given(doc).values():
            top = max([top] + [sdn._number(n) for n in kept])
        for sketch in sketches:
            written += 1 if sdn.keep(sketch, old=opening, top=top) else 0
            top = max([top] + [sdn._number(n) for n in (sdn._stored(sketch) or {}).values()])
        used = {n for kept, own in _given(doc).values() for n in kept + own}
        found, new = names(doc, rows, used=used)
        by_object = {}
        for obj_name, path in new:
            by_object.setdefault(obj_name, {})[path] = found[(obj_name, path)]
        for obj_name, more in by_object.items():
            obj = doc.getObject(obj_name)
            if obj is None:
                continue
            _write(obj, dict(stored(obj), **more))
            written += 1
        if gdoc is not None and not was and gdoc.Modified:
            gdoc.Modified = False  # (names given out: nothing of the design changed)
        if written:
            from . import log

            log(
                "model parameter names kept in %s (%d object(s)%s)"
                % (doc.Label, written, ", as it was opened" if opening else "")
            )
        return written
    except Exception as exc:
        from . import log

        log("model parameter names not kept: %s" % exc)
        return 0


def _write(obj, mapping):
    if PROP not in obj.PropertiesList:
        # hidden (4) and an output (8): a name never makes the step recompute
        obj.addProperty("App::PropertyMap", PROP, "Fission180", "Model parameter names", 12)
    setattr(obj, PROP, mapping)


def rename(doc, row, new):
    """Give the model parameter of Change Parameters' `row` the name `new` (raises
    ParameterError with the reason)."""
    from . import parameters
    from . import parameters_core as core

    new = (new or "").strip()
    core.check_name(new)
    if new in core.FREECAD_WORDS:
        raise core.ParameterError(tr("'{name}' is a unit name for FreeCAD; pick another name.", name=new))
    if new in parameters.user_names(doc):
        raise core.ParameterError(
            tr("'{name}' is the name of a user parameter already; pick another name.", name=new)
        )
    keep_all(doc)
    obj = doc.getObject(row["object"])
    if obj is None:
        raise core.ParameterError(tr("This parameter's step is gone."))
    path = row["path"]
    index = None
    if path.startswith(".Constraints["):
        index = int(path[len(".Constraints[") : -1])
    for entry in parameters.dimension_entries(doc):
        mine = (
            entry["sketch"] == obj.Name and entry["index"] == index
            if index is not None
            else entry.get("object") == obj.Name and entry.get("path") == path
        )
        if entry["name"] == new and not mine:
            raise core.ParameterError(
                tr("'{name}' is the name of another model parameter ({place}); pick another name.", name=new, place=entry["where"][0])
            )
    if index is None:
        _write(obj, dict(stored(obj), **{path: new}))
        return
    constraint = obj.Constraints[index]
    if constraint.Name:
        obj.renameConstraint(index, new)  # (FreeCAD's own name: its formulas follow it)
        return
    keys = dict(sdn._keys(obj))
    if index not in keys:
        raise core.ParameterError(tr("This dimension cannot be renamed."))
    mapping = sdn._stored(obj) or {}
    mapping[keys[index]] = new
    if PROP not in obj.PropertiesList:
        obj.addProperty("App::PropertyMap", PROP, "Fission180", "Dimension names", 12)
    setattr(obj, PROP, mapping)


# -- watching: a new step gets its numbers as it is made -------------------------------------
class _Watch:
    """After each finished undo step, the step sizes made in it get their numbers (from a
    timer: never inside FreeCAD's signal; with the window only). A deleted object's numbers
    go into the design's counter, so they are not given again."""

    gui = False

    def slotCommitTransaction(self, doc):
        if not self.gui or _SAME_SIZES[0]:
            return
        try:
            name = doc.Name
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, lambda: _keep_later(name))
        except Exception:
            pass

    def slotDeletedObject(self, obj):
        try:
            if PROP not in obj.PropertiesList:
                return
            numbers = [sdn._number(n) for n in dict(getattr(obj, PROP)).values()]
            if numbers and max(numbers) > sdn.counter(obj.Document):
                sdn.bump(obj.Document, max(numbers))
        except Exception:
            pass


_SAME_SIZES = [0]


@contextlib.contextmanager
def same_sizes():
    """In this block an undo step ends that made and changed no size (components moved): the names of
    all sizes of the design are not read for it."""
    _SAME_SIZES[0] += 1
    try:
        yield
    finally:
        _SAME_SIZES[0] -= 1


def _keep_later(doc_name):
    try:
        import FreeCAD as App

        if doc_name not in App.listDocuments() or App.getActiveTransaction():
            return  # (closed; or another step is open: its own end keeps them)
        doc = App.getDocument(doc_name)
        gdoc = sdn._gui_doc(doc)
        if gdoc is not None and gdoc.getInEdit() is not None:
            return  # (a sketch is open: it keeps its own names; no step is made meanwhile)
        keep_all(doc)
    except Exception as exc:
        from . import warn

        warn("model parameter names: %s" % exc)


_watch = {"observer": None}


def watch():
    """Start keeping the names of new step sizes and the numbers of deleted ones (once)."""
    if _watch["observer"] is not None:
        return
    try:
        import FreeCAD as App

        _watch["observer"] = _Watch()
        _watch["observer"].gui = bool(App.GuiUp)
        App.addDocumentObserver(_watch["observer"])
    except Exception:
        _watch["observer"] = None
