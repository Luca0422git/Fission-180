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
import re

import FreeCAD as App

from .. import change_log
from . import person_units, step_words
from .change_notes import _num

CUT_SPLIT = 80  # faces up to which a list of steps works out what a cut really took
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
    return "(%s, %s, %s)%s" % (_n(p.x), _n(p.y), _n(p.z), _unit_after())


def _n(value):
    """A length (mm) in the design's unit: "12.7", or "1/2" in a design in inches."""
    own = person_units.unit()
    return _num(round(value, 3) + 0.0) if own[0] == "mm" else person_units.number(value, own)


def _unit_after():
    """ " in" after numbers that carry no unit in a design in mm; "" there."""
    name = person_units.unit()[0]
    return "" if name == "mm" else " " + name


def _with_unit(value):
    return "%s %s" % (_n(value), person_units.unit()[0])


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
    return ", ".join(said) + _unit_after()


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
                shown = _num(round(value, 3)) if c.Type == "Angle" else _n(value) + _unit_after()
                rows.append("%s %s%s" % (c.Name, shown, " (= %s)" % formula if formula else ""))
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


def others_words(feature):
    """ " It also cut Box body (bodies: the ones it may act on)." when an extrude, revolve, sweep
    or loft went through more than its own body: a lid's bore cut the box too, and the answer
    named only the lid (blind round 2)."""
    try:
        from .. import extrude_bodies

        if not hasattr(feature, "Document") or not extrude_bodies.followers_of(feature):
            return ""
        from .. import bodies

        own = bodies.body_of(feature)
        names = [b.Label for b in extrude_bodies.acted_on(feature) if b is not own]
        did = {"cut": "cut", "join": "joined", "intersect": "trimmed"}.get(
            extrude_bodies.lead_operation(feature), "changed"
        )
        if not names:
            return ""
        return " It also %s %s (bodies names the ones it acts on)." % (did, ", ".join(names))
    except Exception:
        return ""


def facts(made):
    """What the step is (step_words) with where it is when that is one thing with it: "4 edges,
    at x 0 to 10, y 0 to 40, z 30"."""
    return step_words.words(made) + edges_at(made)


def edges_at(feature):
    """ ", at x 0 to 10, y 0 to 40, z 30" (a fillet's or chamfer's edges)"""
    try:
        from . import step_words

        base, edges = step_words.picked_edges(feature)
        if not edges:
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


def bevel_words(feature):
    """ " The bevel lies at x -16 to 16, y -16 to 16, z 28 to 40." of a chamfer with two
    distances: which of them goes which way is seen from nothing else."""
    try:
        sizes = [float(getattr(feature, n)) for n in ("Size1", "SizeB1")]
        if abs(sizes[0] - sizes[1]) < 1e-6:
            return ""
        base = feature.BaseFeature.Shape
        change = base.cut(feature.Shape) if base.Volume > feature.Shape.Volume else (
            feature.Shape.cut(base))  # fmt: skip
        return " The bevel lies at %s." % ranges(_box(change))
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
            " Look: the part is only %s x %s x %s %s. A plain number is millimetres: if inches "
            'were meant, give each size as a text with its unit ("3 in", "1/4 in"), or times '
            "25.4." % (*(_n(v) for v in size), person_units.unit()[0])
        )
    except Exception:
        return ""


def _hollow(face):
    """Whether a cylinder face is a hole's (its outside points to its axis; the face's own
    "Reversed" says nothing alone: the hole of an extruded sketch is not)."""
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    axis = face.Surface.Axis
    arm = face.valueAt(u, v) - face.Surface.Center
    arm = arm - axis * arm.dot(axis)
    return face.normalAt(u, v).dot(arm) < 0


PARTS_SAID = 12  # parts of a file described in its answer


def imported_words(made):
    """ "\nParts: Leaf (id 'Component', body 'Body001'): 2 holes 4 mm across along Z, ..." of the
    parts a file brought: what a joint and a change of its holes need, which took three calls
    more (blind round 3)."""
    from .. import components

    rows = []
    try:
        for body in made[:PARTS_SAID]:
            part = components.container_of(body)
            name = "%s (id %r, body %r)" % (part.Label, part.Name, body.Name) if part else (
                "%s (id %r)" % (body.Label, body.Name))  # fmt: skip
            rounds = round_faces(body.Shape) if len(body.Shape.Faces) <= SPLIT else ""
            rows.append(name + (": " + rounds if rounds else ""))
    except Exception:
        pass
    if not rows:
        return ""
    more = " %d more: query_geometry." % (len(made) - len(rows)) if len(made) > len(rows) else ""
    return "\nParts: %s.%s" % ("; ".join(rows), more)


def round_faces(shape, most=6):
    """ "4 holes 4 mm across along Z, 1 pin 8 mm across along Y": the whole round faces."""
    found = {}
    for face in shape.Faces:
        if face.Surface.TypeId != "Part::GeomCylinder":
            continue
        u0, u1 = face.ParameterRange[:2]
        axis, middle = face.Surface.Axis, face.Surface.Center
        way = "along " + direction(axis if max(axis, key=abs) > 0 else axis * -1.0).lstrip("+")
        key = ("hole" if _hollow(face) else "pin", round(face.Surface.Radius * 2, 4), way)
        foot = middle - axis * middle.dot(axis)
        line = tuple(round(c, 2) + 0.0 for c in foot)
        lines = found.setdefault(key, {})
        lines[line] = lines.get(line, 0.0) + abs(u1 - u0)
    said = []
    for (kind, across, way), lines in sorted(found.items(), key=lambda r: r[0][1]):
        whole = sum(1 for turned in lines.values() if turned > 6.2)  # (a rounded corner is none)
        if whole:
            said.append("%d %s%s %s across %s" % (
                whole, kind, "" if whole == 1 else "s", _with_unit(across), way))  # fmt: skip
    return ", ".join(said[:most]) + (", and more" if len(said) > most else "")


def pressed_words(step):
    """ " The 2 holes are 5 mm across now (they were 4)." when round faces were pressed: a hole
    grows with a negative distance, and no text said which way (blind round 2)."""
    try:
        source, names = step.Faces
        by, rows = step.Distance.Value, {}
        for name in names:
            face = source.Shape.getElement(name)
            if type(face.Surface).__name__ != "Cylinder":
                return ""
            hole = _hollow(face)
            old = face.Surface.Radius
            rows.setdefault((hole, round(2 * old, 4)), []).append(name)
        said = []
        for (hole, old), found in rows.items():
            new = old - 2 * by if hole else old + 2 * by
            what = ("round hole" if hole else "round side") + ("s" if len(found) > 1 else "")
            said.append(
                "The %s%s %s %s across now (before: %s)."
                % ("%d " % len(found) if len(found) > 1 else "", what,
                   "are" if len(found) > 1 else "is", _with_unit(new), _n(old))  # fmt: skip
            )
        return " " + " ".join(said[:3])
    except Exception:
        return ""


def words(tool, made):
    """What the answer of a tool that made this step says about where it is."""
    if tool in ("create_sketch", "create_curve_sketch"):
        return offset_words(made) + sketch_words(made)
    if tool in ("extrude", "hole"):
        return reach_words(made) + others_words(made) + inch_words(made)
    if tool == "construct_plane":
        return plane_words(made)
    if tool in ("fillet", "chamfer"):
        return bevel_words(made)  # (how many, how big and where is said with its id: facts)
    if tool == "revolve":
        return others_words(made) + inch_words(made)
    if tool in ("sweep", "loft"):
        return others_words(made)
    if tool == "gear":
        return mesh_words(made)
    if tool == "press_pull":
        return thread_words(made) or pressed_words(made)
    if tool == "thread" and not getattr(made, "Modeled", True):
        return " Drawn only, not cut (modeled true cuts it)."
    if tool == "thread":
        return thread_words(made)
    return ""


def thread_words(made):
    """ " Cut: 64.16 mm major, 59.97 mm minor diameter (inside thread)." of a modeled Thread
    step: the class's tolerance and moved faces make them other than the thread's name says."""
    try:
        from .. import thread

        if not (thread.is_thread(made) and made.Modeled):
            return ""
        said = []
        for internal, large, small in thread.cut_diameters(made):
            kind = "inside" if internal else "outside"
            text = "%.2f mm major, %.2f mm minor diameter (%s thread)" % (large, small, kind)
            if text not in said:
                said.append(text)
        if not said:
            return ""
        from . import thread_facts

        return " Cut: %s.%s" % ("; ".join(said), thread_facts.play_words(made))
    except Exception:
        return ""


def mesh_words(made):
    """ " To mesh with Gear1 (20 teeth): centres 45 mm apart; ..." for a gear made beside another
    one: no tool says how far apart and how far turned."""
    from .. import gear

    try:
        own = gear.read(made)[1]
        others = [
            (o, gear.read(o)[1])
            for o in made.Document.Objects
            if o.Name != made.Name and gear.is_gear(o)
        ]
        others = [(o, r) for o, r in others if r["type"] == own["type"] == "spur"]
        if not others:
            return ""
        other, its = others[-1]
        name = "%s (%d teeth)" % (other.Label, its["teeth"])

        def module(o):
            return 25.4 / o["diametral_pitch"] if o["standard"] == "english" else o["module"]

        if abs(module(own) - module(its)) > 1e-6 or own["pressure_angle"] != its["pressure_angle"]:
            return (
                " It cannot mesh with %s: that one has module %s and a pressure angle of %s."
                % (name, _num(module(its)), _num(its["pressure_angle"]))
            )
        apart = module(own) * (own["teeth"] + its["teeth"]) / 2
        turn = ""
        if own["teeth"] % 2 == 0:
            turn = ", and beside it along X turned %s degrees, else tooth meets tooth" % _num(
                180.0 / own["teeth"]
            )
        return " To mesh with %s: centres %s mm apart%s." % (name, _num(apart), turn)
    except Exception:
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


def own_plane(sketch):
    """ "XY" for a sketch on (or off) one of the origin's planes, else ""."""
    try:
        on = [o for o, _subs in sketch.AttachmentSupport]
        role = str(getattr(on[0], "Role", "")) if len(on) == 1 else ""
        return role[:2] if role.endswith("_Plane") else ""
    except Exception:
        return ""


def level(sketch):
    """ "fixed 10 mm off XY": a sketch that keeps its height when the part below it changes (halved
    with everything else, a block stayed up in the air). "40.2 mm off XY = box_height + lid_lift"
    for one that follows a formula: it said "fixed" too, and four of six readers of blind round 3
    looked for what was wrong. "" for one on its plane or on a face."""
    try:
        plane = own_plane(sketch)
        at, formula = offset_of(sketch)
        if not plane or (abs(at) < 1e-6 and not formula):
            return ""
        if formula:
            return "%s off %s = %s" % (_with_unit(at), plane, formula)
        return "fixed %s off %s (edit_step offset moves it)" % (_with_unit(at), plane)
    except Exception:
        return ""


def offset_of(sketch):
    """(a sketch's distance from its plane in mm, + along +X, +Y, +Z as create_sketch's offset;
    the formula it follows, or "")."""
    from .. import parameters, parameters_core

    off = sketch.AttachmentOffset.Base.z
    held = {p.lstrip("."): e for p, e in sketch.ExpressionEngine}
    formula = held.get(parameters.OFFSET_PATH.lstrip("."), "")
    formula = parameters_core.from_freecad(formula, sketch.Name) if formula else ""
    if own_plane(sketch) != "XZ":
        return off + 0.0, formula
    if formula:  # (FreeCAD's XZ looks to -Y: "-thick" there is thick towards +Y)
        inner = formula[1:].strip() if formula.startswith("-") else None
        if inner and re.match(r"^(\w+|-\w+|\((?:[^()]|\([^()]*\))*\))$", inner):
            formula = inner[1:-1] if inner.startswith("(") else inner
        else:
            formula = "-(%s)" % formula
    return 0.0 - off, formula


def extrude_way(feature):
    """ "+Z": the way an extrude goes from its profile; "" for one that goes both ways, one on
    faces, or any other step."""
    try:
        from .. import extrude

        if getattr(feature, "TypeId", "") not in ("PartDesign::Pad", "PartDesign::Pocket"):
            return ""
        profiles, options = extrude.read(feature)
        sketch = profiles[0] if len(profiles) == 1 else None
        sketch = sketch[0] if isinstance(sketch, (tuple, list)) else sketch
        if options["direction"] != "one_side" or sketch.TypeId != "Sketcher::SketchObject":
            return ""
        side = extrude.fusion_side(sketch) * (-1.0 if options["distance"] < 0 else 1.0)
        return direction(sketch.Placement.Rotation.multVec(App.Vector(0, 0, 1)) * side)
    except Exception:
        return ""


def ways_from(sketch):
    """ " Extrude2 goes -Z from it." for the extrudes of a sketch that was moved: a cut that
    began on top of the plate leaves the part when its sketch goes to the bottom."""
    try:
        rows = [(o.Label, extrude_way(o)) for o in dict.fromkeys(sketch.InList)]
        rows = [row for row in rows if row[1]]
        return " %s." % ", ".join("%s goes %s from it" % r for r in rows[:4]) if rows else ""
    except Exception:
        return ""


def offset_words(sketch):
    """ " Offset 9.525 mm = plate_thickness." of a sketch just made off its plane by a formula."""
    try:
        at, formula = offset_of(sketch)
        return " Offset %s = %s." % (_with_unit(at), formula) if formula else ""
    except Exception:
        return ""


def minus_side(sketch):
    """The names of a sketch's distances from its (0, 0) that go to the minus side: a dimension
    has no sign (g1.x 4 is a hole at -4), and a new value keeps the side."""
    names = []
    try:
        for c in sketch.Constraints:
            k = {"DistanceX": 0, "DistanceY": 1}.get(c.Type)
            ends = ((c.First, c.FirstPos), (c.Second, c.SecondPos))
            if k is None or not c.Name or (-1, 1) not in ends:
                continue
            other = ends[1] if ends[0] == (-1, 1) else ends[0]
            if other[0] >= 0 and other[1] and sketch.getPoint(*other)[k] < -1e-6:
                names.append(c.Name)
    except Exception:
        return []
    return names


def minus_words(sketch):
    names = minus_side(sketch)
    if not names:
        return ""
    more = " and %d more" % (len(names) - 8) if len(names) > 8 else ""
    return "minus side of (0, 0): %s%s" % (", ".join(names[:8]), more)


_SPOTS = change_log.Kept(errors=False)  # {step: {the design's unit: what spot said}}


def spot(obj):
    """_spot in the design's unit, kept until something the step is built on changes: in a big design every
    get_timeline and inspect_design cut each small tool out of its body again, for seconds (2026-12-29)."""
    own = person_units.unit()
    kept = _SPOTS.values(obj.Document).setdefault(obj.Name, {})
    if own not in kept:
        kept[own] = person_units.sentences(_spot(obj), own)
    return kept[own]


def _spot(obj):
    """Where a step is, for a list of steps: "6 across at x 13, y 13, z 0 to 7"; "4 edges, x 0 to
    86, y 0 to 64, z 7"; "x 33 to 57, y 26 to 39, z 4 to 7". A design somebody else made calls
    its steps Extrude 1 to Extrude 9: this tells which one is the front right hole. "" for a step
    that has no place of its own (a pattern)."""
    try:
        from .. import pattern

        if obj.TypeId == "Sketcher::SketchObject":
            return ". ".join(filter(None, (level(obj), minus_words(obj))))
        if getattr(obj, "Fission180Type", "") == "Thread":
            from . import thread_facts

            return thread_facts.line(obj)
        if obj.isDerivedFrom("PartDesign::DressUp"):
            said = facts(obj)  # ("4 edges, radius 2 mm, at x 0 to 86, y 0 to 64, z 7")
            return said.replace(", at ", ", ") if step_words.picked_edges(obj)[1] else said
        if not pattern.is_add_sub(obj) or obj.AddSubShape.isNull():
            return ""
        tool = pattern.add_sub_shape(obj)
        if len(tool.Faces) > SPLIT:
            return ranges(tool.BoundBox)
        box = _box(tool)
        base = getattr(obj, "BaseFeature", None)
        if pattern.is_subtractive(obj) and base is not None and not base.Shape.isNull():
            cut = box.intersected(base.Shape.BoundBox)
            box = cut if cut.isValid() else box
            if len(base.Shape.Faces) <= CUT_SPLIT and len(tool.Faces) <= CUT_SPLIT:
                # (what it really takes, as its own answer said: a hole through a bracket's wall
                # was "x 0 to 150" in the list and "0 to 2" there, blind round 3)
                taken = tool.common(base.Shape)
                box = _box(taken) if taken.Solids else box
        rounds, axis = _rounds(tool)
        if not rounds:
            return ranges(box)
        said = dict(zip("xyz", ranges(box).split(", ")))
        if len(rounds) == 1:
            ((radius, middle),) = rounds
            for k, name in enumerate("xyz"):
                if k != axis:
                    said[name] = "%s %s" % (name, _n(middle[k]))
            return "%s across at %s" % (
                _n(2 * radius) + _unit_after(), ", ".join(said[n] for n in "xyz"))  # fmt: skip
        plane = [k for k in range(3) if k != axis]
        spots = ["(%s, %s)" % tuple(_n(m[k]) for k in plane) for _r, m in rounds[:4]]
        more = " and %d more" % (len(rounds) - 4) if len(rounds) > 4 else ""
        sizes = sorted({_n(2 * r) for r, _m in rounds})
        return "%d round, %s across at %s %s%s, %s" % (
            len(rounds), " / ".join(sizes) + _unit_after(), "".join("xyz"[k] for k in plane),
            " ".join(spots), more, said["xyz"[axis]],
        )  # fmt: skip
    except Exception:
        return ""


def _rounds(tool):
    """([(radius, middle)], axis 0 | 1 | 2) when the shape is nothing but whole round pins along
    one of the axes, else ([], None)."""
    found, axis = {}, None
    for face in tool.Faces:
        kind = face.Surface.TypeId
        if kind == "Part::GeomPlane":
            continue
        if kind != "Part::GeomCylinder":
            return [], None
        way = face.Surface.Axis
        k = max(range(3), key=lambda n: abs(way[n]))
        if abs(abs(way[k]) - 1) > 1e-6 or axis not in (None, k):
            return [], None
        axis = k
        middle, r = face.Surface.Center, face.Surface.Radius
        key = tuple(round(middle[n], 4) for n in range(3) if n != k)
        turn = face.ParameterRange[1] - face.ParameterRange[0]
        old = found.get(key, (r, middle, 0.0))
        found[key] = (max(r, old[0]), middle, old[2] + turn * (abs(old[0] - r) < 1e-6))
    if axis is None or any(turn < 6.28 for _r, _m, turn in found.values()):
        return [], None
    flats = [f for f in tool.Faces if f.Surface.TypeId == "Part::GeomPlane"]
    if any(any(e.Curve.TypeId != "Part::GeomCircle" for e in f.Edges) for f in flats):
        return [], None
    return [(r, m) for r, m, _t in found.values()], axis
