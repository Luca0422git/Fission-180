# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a step went, said in the answer (ai-solid, round 2, 2026-12-22).

An AI app does not see the part. By habit it takes "top" for whatever a selector finds,
expects a sketch on a face to have the axes it imagines, a plus on Front to come towards it,
and a number in inches to be inches; each gave a part that was wrong and an answer that said
"Done". These sentences give the facts to notice it by: which face, which axes, which way, from
where to where. Coordinates are the body's own, as query_geometry gives them. Every function
returns "" when it has nothing to say; none raises. A fact the answer has already is not said
again (2026-12-22): what a step is and its sizes are step_words', the bodies' sizes the
summary's (executor.summary)."""

import math

import math

import FreeCAD as App

from . import step_words
from .change_notes import _num

SPLIT = 200  # faces beyond which a shape's quick box is used, not the exact one
BIGGER = 1.01  # another face counts as bigger from here
INCH_LONGEST = 24.0  # mm: a part no longer than this, no thicker than INCH_THIN, and with a
INCH_THIN = 1.0  # size that is a fraction of an inch, was probably meant in inches


def direction(v):
    """ "+X", "-Z", or "(0.12, -0.14, 0.98)"."""
    for name, axis in (("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1))):
        along = v.dot(App.Vector(*axis))
        if abs(abs(along) - 1) < 1e-6:
            return ("+" if along > 0 else "-") + name
    return "(%s, %s, %s)" % (_num(v.x), _num(v.y), _num(v.z))


def point(p):
    return "(%s, %s, %s)" % (_n(p.x), _n(p.y), _n(p.z))


def _n(value):
    return _num(round(value, 3) + 0.0)


def _box(shape):
    if len(shape.Faces) <= SPLIT:
        try:
            return shape.optimalBoundingBox(False)
        except Exception:
            pass
    return shape.BoundBox


def ranges(box):
    """ "x 0 to 60, y 0 to 40, z 10 (flat)"."""
    said = []
    for axis in "XYZ":
        low, high = getattr(box, axis + "Min"), getattr(box, axis + "Max")
        if high - low < 1e-4:
            said.append("%s %s" % (axis.lower(), _n(low)))
        else:
            said.append("%s %s to %s" % (axis.lower(), _n(low), _n(high)))
    return ", ".join(said)


def _picked_face(sketch):
    for obj, subs in sketch.AttachmentSupport or []:
        for sub in subs:
            if sub.startswith("Face"):
                return obj, sub
    return None, None


def face_normal(shape, name):
    from .ops import selectors

    return selectors.face_normal(shape.getElement(name))


def face_words(shape, name):
    """Which flat face was picked, and that a bigger one faces the same way ("the top" of a
    plate with a post on it is the post's end for {"at": z max})."""
    from .ops import selectors

    face = shape.getElement(name)
    if face.Surface.TypeId != "Part::GeomPlane":
        return ""
    normal = selectors.face_normal(face)
    normal = App.Vector(*normal)
    text = "the face at %s, facing %s" % (ranges(face.BoundBox), direction(normal))
    big = face
    for other in shape.Faces:
        if other.Surface.TypeId != "Part::GeomPlane" or other.Area <= big.Area * BIGGER:
            continue
        if (App.Vector(*selectors.face_normal(other)) - normal).Length < 1e-6:
            big = other
    if big is not face:
        text += " (not the biggest one facing that way: that is at %s)" % ranges(big.BoundBox)
    return text


def sketch_words(sketch):
    """ " It is on the face at ...: its (0, 0) is at ..., x goes +X, y goes +Z, an extrude
    goes +Y." ("" for a sketch on XY, where nothing is turned)"""
    try:
        if sketch.TypeId != "Sketcher::SketchObject":
            return ""
        from .. import extrude

        put = sketch.Placement
        x, y, own = (
            put.Rotation.multVec(App.Vector(*v)) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        )
        toward = own * extrude.new_extrude_side(sketch)
        base, name = _picked_face(sketch)
        turned = (x - App.Vector(1, 0, 0)).Length > 1e-6 or (y - App.Vector(0, 1, 0)).Length > 1e-6
        if name is None and not turned:
            return ""
        text = ""
        if name is not None:
            text = " It is on " + face_words(base.Shape, name) + "."
        axes = "x goes %s, y goes %s" % (direction(x), direction(y))
        if math.hypot(put.Base.dot(x), put.Base.dot(y)) > 1e-6:  # (not over the body's own)
            text += " Its (0, 0) is at %s, %s" % (point(put.Base), axes)
        elif turned:
            text += " Its " + axes
        else:
            text += " Its x, y are the body's"
        if name is None:
            return text + "; an extrude goes %s." % direction(toward)
        out = App.Vector(*face_normal(base.Shape, name)).dot(toward) > 0
        return text + "; an extrude goes %s, %s." % (
            direction(toward),
            "out of the part: a cut needs flip true" if out else "into the part: a join needs flip true",
        )
    except Exception:
        return ""


SIZES_SAID = 24  # (get_sketch lists the rest)


def size_words(sketch, said="", names=None):
    """ " Dimensions: plate.width 80, plate.height 60 (= Width); at 0: plate.x, plate.y. Fully
    locked." What the sketch is held by, by the names set_sketch_dimension takes, and whether
    anything can still move (blind round 1: neither was in the answer). said: the answer so
    far (an outline's dimensions are in it, with where each lies); names: only the dimensions
    of these shapes (what was added to a sketch)."""
    try:
        if sketch.TypeId != "Sketcher::SketchObject":
            return ""
        from .. import parameters_core, sketch_explain

        formulas = {
            path.lstrip("."): parameters_core.from_freecad(text, sketch.Name)
            for path, text in sketch.ExpressionEngine
        }
        rows, zero = [], []
        for i, c in enumerate(sketch.Constraints):
            if not c.Name or not c.Driving or (names and c.Name.split(".")[0] not in names):
                continue
            if c.Type not in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"):
                continue
            if " %s " % c.Name in said:
                continue
            formula = formulas.get("Constraints.%s" % c.Name) or formulas.get("Constraints[%d]" % i)
            value = math.degrees(c.Value) if c.Type == "Angle" else c.Value
            if abs(value) < 1e-9 and not formula:
                zero.append(c.Name)
            else:
                rows.append("%s %s%s" % (c.Name, _n(value), " (= %s)" % formula if formula else ""))
        text = ""
        if rows:
            more = len(rows) - SIZES_SAID
            text = " Dimensions: " + ", ".join(rows[:SIZES_SAID])
            text += " and %d more (get_sketch)" % more if more > 0 else ""
            text += "; at 0: %s" % ", ".join(zero[:6]) if zero else ""
            text += "."
        if sketch_explain.fully_constrained(sketch):
            return text + " Fully locked: nothing can be dragged."
        free = int(sketch.getDoF() if hasattr(sketch, "getDoF") else sketch.DoF)
        if free:
            text += " Not locked: it can still move in %d way%s (sketch_autoconstrain locks it)." % (
                free, "" if free == 1 else "s",
            )  # fmt: skip
        return text
    except Exception:
        return ""


def reach_words(feature):
    """ " It takes away x 30 to 40, y 10 to 20, z 7 to 10." (what an extrude or hole really
    adds or removes; a through-all's tool is as long as it likes: only what is in the part)"""
    try:
        from .. import pattern

        if not pattern.is_add_sub(feature) or feature.AddSubShape.isNull():
            return ""
        base = getattr(feature, "BaseFeature", None)
        first = base is None or base.Shape.isNull()
        tool = pattern.add_sub_shape(feature)
        cut = pattern.is_subtractive(feature)
        if cut:
            if first:
                return ""
            if len(base.Shape.Faces) <= SPLIT:
                tool = tool.common(base.Shape)  # (only what is really taken)
                if not tool.Solids:
                    return ""
            box = _box(tool).intersected(base.Shape.BoundBox)
            if not box.isValid():
                return ""
        elif first:  # (it is the whole body: the summary has its size and place)
            return ""
        else:
            box = _box(tool)
        return " It %s %s." % ("takes away" if cut else "adds", ranges(box))
    except Exception:
        return ""


def facts(made):
    """What the step is (step_words) with where it is when that is one thing with it: "4 edges,
    at x 0 to 10, y 0 to 40, z 30"."""
    return step_words.words(made) + edges_at(made)


def edges_at(feature):
    """ ", at x 0 to 10, y 0 to 40, z 30" (a fillet's or chamfer's edges)"""
    try:
        base, names = feature.Base
        edges = [n for n in names if n.startswith("Edge")]
        if not edges or not feature.isDerivedFrom("PartDesign::DressUp"):
            return ""
        box = App.BoundBox()
        for name in edges:
            box.add(base.Shape.getElement(name).BoundBox)
        return ", at " + ranges(box)
    except Exception:
        return ""


def plane_words(made):
    """ " It goes through (43.5, 23.5, 28), facing (0.12, -0.14, 0.98)." (a construction plane
    at an angle can lean either way: only a picture told which)"""
    try:
        if made.TypeId != "PartDesign::Plane":
            return ""
        put = made.getGlobalPlacement()
        normal = put.Rotation.multVec(App.Vector(0, 0, 1))
        return " It goes through %s, facing %s." % (point(put.Base), direction(normal))
    except Exception:
        return ""


def _inch_fraction(value):
    """0.25, 0.125, 1.0625: a sixteenth of an inch nobody writes for millimetres."""
    return (
        value > 0
        and abs(value * 16 - round(value * 16)) < 1e-9
        and abs(value * 10 - round(value * 10)) > 1e-9
    )


def looks_like_inches(size, numbers=()):
    """Whether a part this small (its box, mm), with these other sizes in it, was meant in
    inches: at most 24 long, at most 1 thick, and a sixteenth of an inch among its numbers."""
    size = sorted(size)
    if not size or size[-1] > INCH_LONGEST or size[0] > INCH_THIN or size[0] <= 0:
        return False
    return any(_inch_fraction(round(v, 6)) for v in [*size, *numbers])


def inch_words(feature):
    try:
        box = _box(feature.Shape)
        size = [box.XLength, box.YLength, box.ZLength]
        numbers = []
        profile = getattr(feature, "Profile", None)
        sketch = profile[0] if isinstance(profile, (tuple, list)) else profile
        for c in getattr(sketch, "Constraints", None) or []:
            if c.Type in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter"):
                numbers.append(abs(c.Value))
        if not looks_like_inches(size, numbers):
            return ""
        return (
            " Look: the part is only %s x %s x %s mm. A plain number is millimetres: if inches "
            'were meant, give each size as a text with its unit ("3 in", "1/4 in"), or times '
            "25.4." % tuple(_n(v) for v in size)
        )
    except Exception:
        return ""


def words(tool, made):
    """What the answer of a tool that made this step says about where it is."""
    if tool in ("create_sketch", "create_curve_sketch"):
        return sketch_words(made)
    if tool in ("extrude", "hole"):
        return reach_words(made) + inch_words(made)
    if tool == "construct_plane":
        return plane_words(made)
    if tool == "revolve":
        return inch_words(made)
    return ""


def several_faces(shape, names):
    """ "it picks 3: at x 0 to 60, ... facing +Z; at ..." for a selector that must pick one."""
    from .ops import selectors

    said = []
    for name in names[:4]:
        face = shape.getElement(name)
        text = ranges(face.BoundBox)
        if face.Surface.TypeId == "Part::GeomPlane":
            text += " facing " + direction(App.Vector(*selectors.face_normal(face)))
        said.append(text)
    more = " and %d more" % (len(names) - 4) if len(names) > 4 else ""
    return "%s%s" % ("; ".join(said), more)
