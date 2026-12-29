# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a face of the part was made by: "Sketch1.g4/GXTR", the side of the extrude that came from
the sketch's fourth curve; "Sketch1.g4/GXTR/GTHK", the inside of that wall after a Shell.

FreeCAD's names of edges and corners do not survive every edit (its shortened names get mixed up
when a sketch's corners are renamed), but the history of a face back to the sketch curve that
made it mostly does. An edge is then what lies between two such faces, however far it moved and
however much it grew: the way Fusion keeps a fillet on "its" edge. refind.py asks for it before it
compares places and sizes.

More ways to an origin, since FreeCAD's names do not lead back to it:
  * a flat side of a revolve ("the end of the hub") has a name made of whichever corners it has; its
    curve is the line of the sketch that turns into it (_revolved);
  * a corner of the sketch is told by the curves that meet in it (_corner);
  * a revolve of a face of the part begins with that face's edges (_from_a_face);
  * two flush faces are one once FreeCAD has merged them, and it is called after one of them, now the
    first and now the last: its origin is all of them, "Sketch1.g1/FAC|Sketch3.g1/FAC" (_merged);
  * a step that keeps no names (Press Pull, Delete Face, Split...) numbers its faces anew. A face of
    it is the face of the step before it that lies on the same surface there (carried.py), and so on
    back to the sketch, or to an imported body: "ImportedShape.f12", its twelfth face.

Only what can be told without doubt has an origin. A face whose name was mixed up, one a sweep or a
loft made: "" (looked for by place and size, as always). No GUI code.
"""

import itertools
import re

_CURVE = re.compile(r"^g(\d+)(v[12])?;SKT$")
_CODE = re.compile(r"^#([0-9a-f]+)(?::([0-9a-f]+))?$")
_TAG = re.compile(r";:H(-?)([0-9a-f]*)(?::([0-9a-f]+))?,([A-Z])$")
# "": taken over as it was; ;:M;CUT: trimmed; ;:M#b1;RFI: merged with the faces #b1 names; ;_2 a
# pattern's second copy; ;SHL: sewn together with the others (Delete Face, Press Pull)
_SAME = re.compile(r"^(;:M\d*(?:#[0-9a-f]+(?::[0-9a-f]+)?)?;[A-Z0-9]+|;SHL)?(;_\d+)?$")
_MERGED = re.compile(r"^;:M\d*#([0-9a-f]+)(?::([0-9a-f]+))?;")
_PIECE = re.compile(r"/K\d+")
MERGED = 6  # flush faces merged into one that are told at most
_COPY = re.compile(r";_(\d+)$")
# ;:G;XTR the side of an extrude, ;:G0;XTR its end, ;FAC its start, ;:U;XTR an edge of its end...
_MADE = re.compile(r"^;(?::([A-Z]\d*)(?:#[0-9a-f]+)?;)?([A-Z0-9]+)")
# ;D1f2: the second, third... element of the same name. The number is a random one (ElementMap.cpp,
# renameDuplicateElement), another one each time: it says nothing. Read as a part of the name, one pattern
# copy in ten was called what another one had been called before, and a sketch on it went there (2026-12-23)
_TWIN = re.compile(r"(;D[0-9a-f]+)+$")
_ANEW = re.compile(r"^(Face|Edge|Vertex)\d+")  # numbered anew: a step that keeps no names
_AREA = ";"  # one area of a sketch, picked by itself ("InternalFace2")
_START, _END = ";FAC", "/G0XTR"  # what an extrude's start did, and its end after that
_FLAT = ";:L;RVL"  # a revolve's flat side, called after its corners
_SWEPT, _LAST = ";:G;RVL", ";RVL"  # the side of a revolve, and the end of a part turn
LONGEST = 400  # steps back at most


class Tails:
    """What was read of the names in one recompute: the faces of 150 steps in a row share all but
    the newest part of their names, and each was read back to its sketch (400 steps: 1.5 s).
    It holds the codes it read (FreeCAD gives the number of a code nobody holds to another)."""

    def __init__(self):
        self._of = []  # [(hasher, {code: (steps from there back, the name it began with, reads)})]
        self.held = []

    def of(self, hasher):
        for one, known in self._of:
            if one.isSame(hasher):
                return known
        self._of.append((hasher, {}))
        return self._of[-1][1]


_tails = {}  # document name -> Tails, while it recomputes


def recomputed(doc_name):
    """The recompute is over (picks.py): the next one reads the names again."""
    _tails.pop(doc_name, None)


def forget(doc_name):
    """The design is closed (picks.py)."""
    from . import carried

    carried.forget(doc_name)
    for kept in (_turned, _corners):
        for key in [key for key in kept if key[0] == doc_name]:
            del kept[key]


def tails_of(doc):
    """The Tails of the recompute that is running, or None. (Also step by step, after one that failed.)"""
    from . import picks

    tails = _tails.get(doc.Name)
    if tails is None and picks.computing(doc):
        tails = _tails[doc.Name] = Tails()
    return tails


def history(shape, name, tails=None, most=LONGEST):
    """[(id of the object, what it did, "F" | "E" | "V")] of element `name`, newest first, and the
    name it began with ("g4;SKT": a sketch's curve 4), or ([], "") when it cannot be told.

    Read from the element's name here: FreeCAD's getElementHistory goes round for ever on a name
    that was mixed up (13 GB of memory, then the system killed FreeCAD; found by the golden
    models, 2026-12-22): do not call it.

    `tails`: Tails, to read what several names share once. `most`: who only asks whether it has more
    steps than that gets no more than one too many, and what is left of the name."""
    text = shape.getElementMappedName(name)
    if not isinstance(text, str):
        return [], ""
    return _history(shape.Hasher, text, tails, most)


def _history(hasher, text, tails=None, most=LONGEST):
    """history() of what is called `text`."""
    # (no hasher: a fillet on a shape without names calls its faces "Face2;:M;FLT;:H41f:7,F")
    known = tails.of(hasher) if tails is not None and hasher is not None else {}
    steps, seen = [], {}  # seen: code -> (steps, reads) before it
    for reads in range(LONGEST):
        code = _CODE.match(text)
        if code is not None:
            if text in seen:
                return [], ""
            tail = known.get(text)
            if tail is not None:
                if reads + tail[2] > LONGEST:
                    return [], ""
                steps += tail[0]
                _keep(known, seen, steps, tail[1], reads + tail[2])
                return steps, tail[1]
            if hasher is None:
                return [], ""
            seen[text] = (len(steps), reads)
            data, text = _read(hasher, int(code.group(1), 16), int(code.group(2) or "0", 16))
            if data is None:
                return [], ""
            if tails is not None:
                tails.held.append(data)
            continue
        tag = _TAG.search(text)
        if tag is None:
            _keep(known, seen, steps, text, reads + 1)
            return steps, text
        begin = tag.start() - int(tag.group(3) or "0", 16)
        if begin < 0:
            return [], ""
        did = text[begin : tag.start()]
        inside = did.rfind(";:H")
        if inside >= 0:  # (an older step's tag among it: only what follows is this step's)
            after = did.find(";", inside + 1)
            begin = tag.start() if after < 0 else begin + after
            did = text[begin : tag.start()]
        steps.append((int(tag.group(2) or "0", 16), _TWIN.sub("", did), tag.group(4)))
        text = text[:begin]
        if len(steps) > most:
            return steps, text
    return [], ""


def _read(hasher, number, index):
    """(FreeCAD's StringID, the text) of a code; (None, "") when it cannot be read. The number after
    the colon stands where the text has a place for it, and nowhere else: "#1e:a" is "#19:a;:H5,V"
    where "#1e" is "#19:;:H5,V", but "#c;:H5,V" where it is "#c;:H5,V". StringID.Data writes "10"
    behind either, and "#19:10" and "#c10" are other names altogether: from the eleventh curve of a
    sketch on, and for all that came from a corner, the history was lost or another one's, and
    could go round in circles (2026-12-23)."""
    plain = hasher.getID(number, 0)
    if plain is None or plain.IsHashed or plain.IsBinary:
        return None, ""
    text = plain.Data
    if not index:
        return plain, text
    first, semi, rest = text.partition(";")
    if first.endswith(":"):
        return plain, "%s%x%s%s" % (first, index, semi, rest)
    if first.startswith("#") or first[-1:].isdigit():
        return plain, text
    return plain, "%s%d%s%s" % (first, index, semi, rest)


def _keep(known, seen, steps, began, reads):
    for code, (before, read) in seen.items():
        known[code] = (steps[before:], began, reads - read)


def origin(owner, name, sketches):
    """The origin of face `name` of `owner`'s shape, or "". `sketches`: {ID: name} of the design's
    sketches (sketches_of)."""
    tails = tails_of(owner.Document)
    steps, began = history(owner.Shape, name, tails)
    if not began:
        if owner.Shape.getElementMappedName(name) not in ("", name, None):
            return ""  # (it has a name, and that name cannot be read)
        steps, began = [], name  # (a shape without names: its own numbers)
    return _merged(owner, name, steps, began, sketches, tails)


def _merged(owner, name, steps, began, sketches, tails, depth=0):
    """The origin of a face, or those of all the flush faces that were merged into it."""
    found = {_origin(owner, name, steps, began, sketches)}
    hasher = owner.Shape.Hasher
    for i, (_tag, did, _kind) in enumerate(steps):
        code = _MERGED.match(did)
        if code is None or depth > 3 or len(found) >= MERGED:
            continue
        _data, text = _read(hasher, int(code.group(1), 16), int(code.group(2) or "0", 16))
        for other in _several(text):
            older, first = _history(hasher, other, tails)
            if first and not _ANEW.match(first):
                made = _merged(owner, name, older, first, sketches, tails, depth + 1)
                found |= {_after(made, steps[:i])}
    found = {one for made in found for one in either(made)}
    if len(found) > 1:  # (pieces of one face, "/K2", are one again)
        found = {_PIECE.sub("", one) for one in found}
    return "|".join(sorted(found)[:MERGED])


def _several(text):
    """The names in "(name|name)", or the one name `text` is."""
    if not (text.startswith("(") and text.endswith(")")):
        return [text] if text else []
    names, depth = [""], 0
    for letter in text[1:-1]:
        depth += (letter == "(") - (letter == ")")
        if letter == "|" and depth == 0:
            names.append("")
        else:
            names[-1] += letter
    return names


def _origin(owner, name, steps, began, sketches):
    from . import taken_over

    doc = owner.Document
    if began.startswith("Edge") and steps and steps[-1][1] in (_SWEPT, _LAST):
        return _after(_from_a_face(doc, steps[-1], began, sketches), steps)
    if _ANEW.match(began):
        from . import carried

        return _after(carried.origin(owner, name, steps, began, sketches), steps)
    if began.startswith(taken_over.FACE):
        return _after(taken_over.origin(doc, steps, began), steps)
    flat = next((i for i, (_tag, did, _kind) in enumerate(steps) if did.startswith(_FLAT)), None)
    if flat:
        return _after(_revolved(doc, steps[flat - 1][0], (tuple(steps[flat:]), began)), steps[:flat])
    found = _CURVE.match(began)
    sketch = sketches.get(steps[-1][0]) if steps else None
    if found is None or sketch is None:
        return ""
    curve = found.group(1)
    if found.group(2):  # (a round on an upright edge: made from a corner of the sketch)
        curve = _corner(doc.getObject(sketch), int(curve), int(found.group(2)[1]))
        if not curve:
            return ""
    made = _after("%s.g%s" % (sketch, curve), steps)
    return _turned_round(made) if _begins_far(doc, steps, began) else made


def _begins_far(doc, steps, began):
    """True for the start or the end of an extrude to two sides that FreeCAD makes from the end of the
    first side to the end of the second: an extrude changed from One side to Two sides had them called
    the other way round, and a round on the top edge went to the bottom one, without a word."""
    from . import carried

    start = next((i for i, (_tag, did, _kind) in enumerate(steps) if did in (_START, _AREA)), None)
    if start is None:
        return False
    made = _extruded(carried._by_number(doc, steps[start][0]))
    if len({_from_far(one) for one in made}) > 1:  # (both are called after the sketch: which extrude?)
        end = start and steps[start - 1][1] == ";:G0;XTR"
        key = (steps[start - 1 if end else start :], began)
        made = [one for one in made if _has_face(one, key)]
    return bool(made) and all(_from_far(one) for one in made)


def _extruded(sketch):
    """The extrudes of a sketch, or of areas copied from it ([it] when it is one itself)."""
    if sketch is None or hasattr(sketch, "SideType"):
        return [sketch] if sketch is not None else []
    found = {}
    for drawn in [sketch] + [o for o in sketch.InList if o.TypeId.startswith("Part::Feature")]:
        for user in drawn.InList:
            if hasattr(user, "SideType") and (user.Profile or (None,))[0] is drawn:
                found[user.Name] = user
    return list(found.values())


def _has_face(extrude, key):
    shape = extrude.AddSubShape
    count = shape.countElement("Face")
    return any(history(shape, "Face%d" % i) == key for i in range(1, count + 1))


def _from_far(extrude):
    try:
        return (
            extrude.SideType == "Two sides"
            and extrude.Type in ("Length", "ThroughAll")
            and extrude.Type2 != "UpToFirst"
            and abs(extrude.TaperAngle.Value) < 1e-9 and abs(extrude.TaperAngle2.Value) < 1e-9
        )  # fmt: skip
    except AttributeError:
        return False


def _turned_round(origin):
    began, start, rest = origin.partition("/FAC")
    if not start or "|" in origin:
        return origin
    return began + start + (rest[len(_END) :] if rest.startswith(_END) else _END + rest)


_corners = {}  # (document, sketch) -> (its shape, {(curve, 1 start | 2 end): the curves there})


def _corner(sketch, curve, end):
    """ "2&3": the curves that meet where curve 2 ends. FreeCAD calls that corner after one of them
    and keeps the name when the other goes: with the corner cut off the outline, the edge that stood
    on it was silently the one at the near end of the cut."""
    key = (sketch.Document.Name, sketch.Name)
    kept = _corners.get(key)
    if kept is None or not kept[0].isSame(sketch.Shape):
        ends = []
        for i, geo in enumerate(sketch.Geometry):
            if not sketch.getConstruction(i) and hasattr(geo, "StartPoint"):
                number = sketch.getGeometryId(i)
                ends += [(number, 1, geo.StartPoint), (number, 2, geo.EndPoint)]
        places = {}
        for number, _which, point in ends:
            places.setdefault(_spot(point), set()).add(number)
        kept = _corners[key] = (
            sketch.Shape,
            {(n, w): "&".join(str(k) for k in sorted(places[_spot(p)])) for n, w, p in ends},
        )
    return kept[1].get((curve, end), "")


def _spot(point):
    return tuple(round(v, 5) + 0.0 for v in point)


def either(origin):
    """The origins of the flush faces that are merged into one ([origin] for a face by itself)."""
    return [one for one in origin.split("|") if one]


def ways(origins):
    """[(origin, ...)]: `origins` with one of each merged face's, in every combination (64 at most)."""
    sides = [either(made) or [""] for made in origins]
    some = itertools.islice(itertools.product(*sides), 64)
    return sorted({tuple(sorted(way)) for way in some})


def alike(was, are, what=None):
    """True when two lists of origins pair up, one by one (merged faces: when they have one in
    common). `what`: root or sketch, to compare only that of them."""
    if len(was) != len(are):
        return False
    a, b = ([{what(o) if what else o for o in either(made)} for made in side] for side in (was, are))
    if len(a) == 2:
        return bool(a[0] & b[0] and a[1] & b[1]) or bool(a[0] & b[1] and a[1] & b[0])
    for one in a:
        hit = next((other for other in b if one & other), None)
        if hit is None:
            return False
        b.remove(hit)
    return True


def an_end(origin):
    """True for the face an extrude starts from or ends with, by itself (merged with no other)."""
    return "|" not in origin and origin.partition("/")[2].startswith(_START[1:])


def extruded_way(doc, origin):
    """1 or -1 when the extrudes of the sketch an origin began in go to one side, all the same way; else 0."""
    if ":" in sketch(origin):
        from . import taken_over

        return taken_over.extruded_way(doc, sketch(origin))
    import FreeCAD as App

    made = _extruded(doc.getObject(sketch(origin)))
    if not made or any(getattr(one, "SideType", "") != "One side" for one in made):
        return 0
    ways = set()
    for one in made:  # (the way it really goes: its sketch may have turned over with the face it is on)
        out = one.Profile[0].Placement.Rotation.multVec(App.Vector(0, 0, -1 if one.Reversed else 1))
        ways.add(next(1 if value > 0 else -1 for value in out if abs(value) > 1e-6))
    return ways.pop() if len(ways) == 1 else 0


def other_end(was, are):
    """True when origins differ in that one is the start of an extrude where the other is its end."""
    ends = [{(root(o), "/".join(o.split("/")[1:3]) == "FAC/G0XTR") for o in side if an_end(o)} for side in (was, are)]
    return any((name, not end) in ends[1] and (name, end) not in ends[1] for name, end in ends[0])


def without_side(origins):
    """`origins` without which side of a Shell's wall it is (carried.INSIDE, OUTSIDE)."""
    from . import carried

    bare = []
    for one in origins:
        for side in (carried.INSIDE, carried.OUTSIDE, "/GTHK"):  # (the last: FreeCAD's Thickness)
            one = one.replace(side, "")
        bare.append(one)
    return tuple(sorted(bare))


def root(origin):
    """What an origin began with ("Sketch1.g4" of "Sketch1.g4/GXTR/GTHK")."""
    return origin.split("/", 1)[0]


def sketch(origin):
    """The sketch an origin began in ("Sketch1" of "Sketch1.g4/GXTR/GTHK"; or what else made it)."""
    began = root(origin)
    return began.rpartition(".")[0] or began


_ROOT = re.compile(r"\.g(\d+)(?:&(\d+))*$")


def newest_curve(doc, name):
    """The highest number a curve of the sketch `name` has (a new curve gets a higher one); 0: no sketch.
    Of a sketch in another design ("Holder:design:Sketch1", taken_over.py): the highest one that made a face."""
    holder, _colon, there = name.partition(":")
    if there:
        from . import taken_over

        made = getattr(doc.getObject(holder), taken_over.MADE_BY, None) or ()
        ones = [one for text in made for one in either(text) if sketch(one) == there]
        return max((k for one in ones for k in _curves(one)), default=0)
    drawn = doc.getObject(name)
    if drawn is None or drawn.TypeId != "Sketcher::SketchObject":
        return 0
    return max((drawn.getGeometryId(i) for i in range(drawn.GeometryCount)), default=0)


def _curves(origin):
    """The numbers of the sketch curves an origin began with, [] when it is from something else."""
    began = root(origin)
    if "|" in origin or _ROOT.search(began) is None:
        return []
    return [int(k) for k in began.rpartition(".g")[2].split("&")]


def was_there(origin, newest):
    """True when the sketch curves an origin began with are no newer than `newest` ({sketch: number})."""
    last, curves = newest.get(sketch(origin), 0), _curves(origin)
    return bool(last and curves) and all(k <= last for k in curves)


def designs(origins):
    """The designs some origins speak of: "" this one, else the solid taken over and the design it is
    from ("DerivedSolid:8a21bd29", taken_over.py). Origins of two designs cannot be compared."""
    return {one.rpartition(":")[0] for o in origins for one in either(o)}


def _after(began, steps):
    """The origin of what `began` was, after `steps` (newest first), or ""."""
    if not began:
        return ""
    made = []
    for i, (_tag, did, kind) in enumerate(steps):
        older = steps[i + 1][2] if i + 1 < len(steps) else kind
        if _SAME.match(did):
            if older != kind:
                return ""  # (a mixed-up name: a step that only trims a face leaves it a face)
            copy = _COPY.search(did)
            if copy is not None:
                made.append("copy" + copy.group(1))
            continue
        op = _MADE.search(did)
        if op is None:
            if did == _AREA and older == "E" and kind == "F":
                made.append(_START[1:])  # (one area of the sketch: the start, as of the whole sketch)
                continue
            return ""
        if (op.group(1) or "").startswith("L") and kind == "F":
            return ""  # (called after one of its edges: the face on the other side of that edge began it.
            # A motor mount's plate, made longer round the wall on it, "came from" the plate's back)
        made.append((op.group(1) or "") + op.group(2))
    return "|".join("/".join([one] + made[::-1]) for one in either(began))


def _from_a_face(doc, step, began, sketches):
    """The origin of what a Revolve of a face of the part made: called after the edges of the copy it
    turns (revolve.FaceLink), here after the face of the part on the other side of that edge."""
    from . import carried

    link = carried._by_number(doc, step[0])
    if link is None or "Picked" not in link.PropertiesList:
        return ""
    try:
        ((owner, (name,)),) = link.Picked
        if step[1] == _LAST:
            return "%s.end" % link.Name
        face = owner.Shape.getElement(name)
        edge = face.Edges[int(re.match(r"Edge(\d+)$", began).group(1)) - 1]
        for i, other in enumerate(owner.Shape.Faces, start=1):
            if not other.isSame(face) and any(e.isSame(edge) for e in other.Edges):
                made = origin(owner, "Face%d" % i, sketches)
                return "|".join("%s.%s" % (link.Name, o.replace("/", "+")) for o in either(made))
    except Exception:
        pass
    return ""


_turned = {}  # (document, revolve) -> (the shape read, {the end of a flat side's name: origin})


def _revolved(doc, number, key):
    """The origin of a revolve's flat side: the line of the sketch that sweeps over it."""
    from . import carried

    revolve = carried._by_number(doc, number)
    if revolve is None or not hasattr(revolve, "AddSubShape"):
        return ""
    shape = revolve.AddSubShape
    kept = _turned.get((doc.Name, revolve.Name))
    if kept is None or not kept[0].isSame(shape):
        try:
            sides = _flat_sides(revolve, shape)
        except Exception:
            sides = {}
        kept = _turned[(doc.Name, revolve.Name)] = (shape, sides)
    return kept[1].get(key, "")


def _flat_sides(revolve, shape):
    profile = revolve.Profile
    sketch = profile[0] if isinstance(profile, tuple) else profile
    if sketch is None or sketch.TypeId != "Sketcher::SketchObject":
        return {}
    at, along = revolve.Base, revolve.Axis
    into = sketch.Placement

    def seen(point):
        """(how far along the axis, how far from it)"""
        d = point - at
        z = d.dot(along)
        return z, (d - along * z).Length

    lines = []
    for i, geo in enumerate(sketch.Geometry):
        if geo.TypeId != "Part::GeomLineSegment" or sketch.getConstruction(i):
            continue
        (z1, r1), (z2, r2) = seen(into.multVec(geo.StartPoint)), seen(into.multVec(geo.EndPoint))
        if abs(z1 - z2) < 1e-6:
            lines.append((z1, min(r1, r2), max(r1, r2), sketch.getGeometryId(i)))
    sides, doubled = {}, set()
    for i, face in enumerate(shape.Faces, start=1):
        if face.Surface.TypeId != "Part::GeomPlane":
            continue
        steps, began = history(shape, "Face%d" % i)
        flat = next((k for k, s in enumerate(steps) if s[1].startswith(_FLAT)), None)
        if flat is None:
            continue
        key = (tuple(steps[flat:]), began)
        spots = [seen(revolve.Placement.multVec(v.Point)) for v in face.Vertexes]
        z, near, far = spots[0][0], min(r for _z, r in spots), max(r for _z, r in spots)
        if any(abs(one[0] - z) > 1e-6 for one in spots):
            continue  # (the end of a part turn: not made by one line)
        if len(face.Wires) == 1 and len(face.Edges) == 1:
            near = 0.0  # (a whole disc: its rim only)
        fits = [
            number
            for z1, r1, r2, number in lines
            if abs(z1 - z) < 1e-6 and abs(r2 - far) < 1e-6 and abs(r1 - near) < 1e-6
        ]
        if key in sides:
            doubled.add(key)
        elif len(fits) == 1:
            sides[key] = "%s.g%d/GRVL" % (sketch.Name, fits[0])
    return {key: made for key, made in sides.items() if key not in doubled}


def all_of(owner, until):
    """[origin of each face of `owner`'s shape]; a face not read by `until` (time.monotonic) has
    none."""
    import time

    doc = owner.Document
    sketches = sketches_of(doc)
    mine = _tails.get(doc.Name) is None
    if mine:
        _tails[doc.Name] = Tails()
    try:
        return [
            origin(owner, "Face%d" % i, sketches) if time.monotonic() < until else ""
            for i in range(1, owner.Shape.countElement("Face") + 1)
        ]
    finally:
        if mine:
            _tails.pop(doc.Name, None)


def sketches_of(doc):
    return {o.ID: o.Name for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"}
