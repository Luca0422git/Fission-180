# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step that uses another part comes out other than it was saved, though nothing it is made from has changed.

A design of a version before stood.py: Lid was moved away after a cut through Holder and Lid, and the design saved
before anything was computed. The file shows the hole in Lid; the first Compute All takes Lid from where it stands now,
and the hole is gone. That is what every version made of it, and where Lid stood is written nowhere, so nothing can be
put right by itself. But it is said, in yellow at the step in the timeline, once it has happened.

Never a guess: after a recompute the step's shape is another one than in the file (other corners AND another volume,
middle or box), while its own values and the shapes of all it uses are the ones of the file. Then only where the parts
stand to each other is left. The words do not say that the part was moved for sure (a version of the program may make
another shape of the same step), and they go when the step is edited, when Undo brings the old shape back, and when
the design is closed. Nothing is written into the design.

`words(obj)` is asked by idle_steps.problem, `look(doc)` runs when a design was opened (it keeps the shapes that are
there: no copies, FreeCAD shares them), `computed(doc)` after each recompute."""

from . import shape_box, shape_print
from .i18n import tr, trn

# what a compute writes itself, and what is only seen
OWN = ("Placement", "Axis", "Base", "Fission180Warning")
OWN += ("Label", "Label2", "Visibility", "ExpressionEngine", "Proxy", "Material", "ShapeMaterial")
SHAPES = ("Part::PropertyPartShape", "Part::PropertyShape", "App::PropertyMap", "App::PropertyPythonObject")
MEASURED = tuple("App::Property" + kind for kind in ("Float", "Length", "Distance", "Angle", "Placement", "Vector"))
TRIES = 20  # (a step whose own values were changed is compared this often, then it is another step)

_saved = {}  # design -> {step: _Saved}
_said = {}  # design -> {step: (the shape that came out, the words, the step of the timeline it belongs to)}


class _Saved:
    __slots__ = ("shape", "values", "given", "tries", "seen")

    def __init__(self, step):
        self.shape = step.Shape
        self.values = _values(step)
        self.given = [(obj.Name, _shape(obj)) for obj in _given(step)]
        self.tries = 0
        self.seen = self.shape  # what it was compared as last


def _values(step):
    """What is set at the step, at the one it belongs to and at its hidden helpers: numbers, choices, texts, picks."""
    from . import stood

    found, own = [], _own(step)
    helpers = {helper.Name for obj in own for helper in _helpers(obj)}
    for obj in own:
        skip = OWN + _driven(obj, helpers)
        for prop in obj.PropertiesList:
            kind = obj.getTypeIdOfProperty(prop)
            made = kind.startswith(SHAPES) or "Output" in obj.getTypeOfProperty(prop)
            if made or prop in stood.MEMORY or prop in skip:
                continue
            if obj.Name in helpers and kind.startswith(MEASURED):
                continue  # (what it measured on the other part, at each compute)
            found.append((obj.Name, prop, _text(getattr(obj, prop))))
    return found


def _driven(obj, helpers):
    """The sizes of a step that a hidden helper of it measures (the depth of a hole To an object)."""
    found = [prop for prop, text in obj.ExpressionEngine if any(name in text for name in helpers)]
    return tuple(found) + (("ThreadDepth",) if "Depth" in found else ())


def _own(step):
    """The step, the one it belongs to, and the hidden ones both are worked out from in their bodies."""
    from . import stood

    found = [obj for obj in (step, stood._lead(step)) if obj is not None]
    return found + [helper for obj in list(found) for helper in _helpers(obj)]


def _helpers(step):
    from . import stood, timeline_ops

    home, found, todo = stood._home(step), {}, [step]
    while todo:
        for obj in todo.pop().OutList:
            if obj is not step and obj.Name not in found and timeline_ops.is_helper(obj) and stood._home(obj) is home:
                if obj.TypeId != "Sketcher::SketchObject":  # (its curves are compared like those of any sketch)
                    found[obj.Name] = obj
                    todo.append(obj)
    return list(found.values())


def _text(value):
    if isinstance(value, (list, tuple)):
        return [_text(one) for one in value]
    if hasattr(value, "TypeId") and hasattr(value, "Name"):
        return value.Name
    return str(value) if isinstance(value, (str, bool, int, float)) or hasattr(value, "Value") else repr(value)


def _given(step):
    """What the step is made from: the solid before it, the sketches, steps and bodies it uses."""
    from . import stood

    own, found = _own(step), {}
    homes = [stood._home(obj) for obj in own]
    for user in own:
        for obj in list(user.OutList) + stood._named(user):
            if obj is not None and not any(obj is other for other in own + homes):
                found[obj.Name] = obj
    return list(found.values())


def _shape(obj):
    """A shape as it is inside its own body (a body's: its last step's), None for what has none."""
    from . import bodies

    shape = getattr(obj.Tip if bodies.is_body(obj) else obj, "Shape", None)
    return None if shape is None or shape.isNull() else shape


def _same(one, other):
    if one is None or other is None:
        return False
    return one.isPartner(other) and one.Placement.isSame(other.Placement, 1e-9)


def _alike(one, other):
    """Is it the same thing? Its corners, or (another version may cut a face in two) its volume, middle and box."""
    if one is None or other is None:
        return one is other
    if _same(one, other):
        return True
    kinds = ("Face", "Edge", "Vertex")
    if all(one.countElement(k) == other.countElement(k) for k in kinds) and shape_print.alike(one, other):
        return True
    a, b = shape_box.plain(one), shape_box.plain(other)
    near = 1e-4 + 1e-6 * a.DiagonalLength
    sides = ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax")
    if max(abs(getattr(a, side) - getattr(b, side)) for side in sides) > near:
        return False
    if not one.Solids or not other.Solids:
        return abs(one.Area - other.Area) <= 1e-6 * max(1.0, abs(one.Area))
    if abs(one.Volume - other.Volume) > 1e-6 * max(1.0, abs(one.Volume)):
        return False
    return one.CenterOfGravity.distanceToPoint(other.CenterOfGravity) <= near


def kept():
    return bool(_saved or _said)


def look(doc):
    """What the steps that use another part are in the file (doc_opened.on_opened)."""
    from . import stood

    kept = {}
    for step in _using(doc):
        if _shape(step) is not None and step.isValid() and not stood.read(step):
            kept[step.Name] = _Saved(step)
    _said.pop(doc.Name, None)
    _saved.pop(doc.Name, None)
    if kept:
        _saved[doc.Name] = kept


def _using(doc):
    """The steps that use another part, or have a hidden helper that does (where an extrude starts). Not the helpers:
    what they measure can be another without the step being another."""
    from . import stood

    found, seen = {}, set()
    todo = [user.step for user in stood._users(doc).all]
    while todo:
        step = todo.pop()
        if step.Name in seen:
            continue
        seen.add(step.Name)
        if _is_part_of_a_body(step):
            found[step.Name] = step
        else:
            todo += [user for user in step.InList if any(one is step for one in _helpers(user))]
    return list(found.values())


def _is_part_of_a_body(step):
    """A step of the timeline, or what one of them makes of another body (hidden too): that body goes on from it."""
    from . import stood, timeline_ops

    if not timeline_ops.is_helper(step):
        return True
    home = stood._home(step)
    return home is not None and home.Tip is step or any(getattr(o, "BaseFeature", None) is step for o in step.InList)


def opened(doc):
    """on_opened calls twice for one opening: what was computed in between is not the file's."""
    try:
        kept = _saved.get(doc.Name)
        if kept is None or not all(doc.getObject(name) is not None for name in kept):
            look(doc)
    except Exception as exc:
        from . import _remember

        _remember("info", "the steps as they were saved: %s" % exc)  # no-tr


def computed(doc):
    """After a recompute: the steps that came out other than they were saved."""
    kept = _saved.get(doc.Name)
    if not kept:
        return
    for name, saved in list(kept.items()):
        step = doc.getObject(name)
        if step is None:
            del kept[name]
            continue
        shape = _shape(step)
        if shape is None or not step.isValid() or _same(shape, saved.seen):
            continue
        saved.seen = shape
        said = _said.get(doc.Name, {}).get(name)
        if said is not None:
            if _alike(said[0], shape) and saved.values == _values(step):
                _said[doc.Name][name] = (shape,) + said[1:]
            else:
                del _said[doc.Name][name]
            continue
        saved.tries += 1
        if saved.tries > TRIES:
            del kept[name]
        elif saved.values == _values(step) and _as_saved(doc, saved.given):
            if _alike(saved.shape, shape):
                del kept[name]
            else:
                _say(doc, step, shape)
    if not kept:
        _saved.pop(doc.Name, None)


def _as_saved(doc, given):
    for name, shape in given:
        obj = doc.getObject(name)
        if obj is None or not _alike(shape, _shape(obj)):
            return False
    return True


def _say(doc, step, shape):
    from . import log

    used, own = _parts(step)
    if not used:
        return
    if len(used) > 3:
        parts = trn("{part} and {n} other part", "{part} and {n} other parts", len(used) - 1, part=used[0])
    else:
        parts = used[0]
        for name in used[1:]:
            parts = tr("{names} and {name}", names=parts, name=name)
    either = (used[:3] + own)[0]
    for name in (used[:3] + own)[1:]:
        either = tr("{names} or {name}", names=either, name=name)
    text = (
        tr("This step came out other than it was saved, though nothing it is made from has changed. It uses {parts}. If {either} was "
        "moved after the step was made, that is why: the step takes the parts from where they stand now. To have it as "
        "it was, move the part back, edit the step, click Use where it stands now, and move the part again.", parts=parts, either=either)
    )
    shown = _shown(step)
    _said.setdefault(doc.Name, {})[step.Name] = (shape, text, shown.Name)
    log("%s: %s" % (shown.Label, text))


def _shown(step):
    """The step of the timeline that `step`, perhaps a hidden one, belongs to: its dialog edits both."""
    from . import stood, timeline_ops

    steps = [obj for obj, _body in timeline_ops.steps(step.Document)]
    if not any(obj is step for obj in steps):
        for obj in steps:
            if any(one is step for one in stood._steps_of(obj)):
                return obj
    return step


def _parts(step):
    """(the labels of the parts it uses, [the label of the one it stands in]): each by the outermost thing that moves
    without the other."""
    from . import stood

    home = stood._home(step)
    own = stood._chain(home) if home is not None else []
    used, inner = [], own
    for obj in stood._used(step):
        chain = stood._chain(obj)
        apart = [holder for holder in chain if holder not in own]
        if apart:
            inner = [holder for holder in inner if holder not in chain]
            if apart[-1].Label not in used:
                used.append(apart[-1].Label)
    return used, [holder.Label for holder in inner[-1:] if holder.Label not in used]


def words(obj):
    """What is to be said of a step of the timeline, or ""."""
    if not _said:
        return ""
    doc = obj.Document
    for name, (shape, text, shown) in _said.get(doc.Name, {}).items():
        if shown == obj.Name:
            step = doc.getObject(name)
            if step is not None and _same(shape, _shape(step)):  # (not after Undo: the old shape is back)
                return text
    return ""


def on_purpose(step):
    """`step`, made by an older Fission 180, is worked out anew now (upgrade.py) and is to come out other than it was
    saved: nothing is said of it, nor of the hidden steps it has. Never raises."""
    try:
        doc = step.Document
        for name in list(_saved.get(doc.Name, ())):
            one = doc.getObject(name)
            if one is None or one is step or _shown(one) is step:
                gone(doc, name)
    except Exception as exc:
        from . import _remember

        _remember("info", "a step of an older version, made anew: %s" % exc)  # no-tr


def gone(doc, name=None):
    """A design is closed, a step of it deleted (Revert: all of them)."""
    for kept in (_saved, _said):
        if name is None:
            kept.pop(doc.Name, None)
        elif doc.Name in kept:
            kept[doc.Name].pop(name, None)
