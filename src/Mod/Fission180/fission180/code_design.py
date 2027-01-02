# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a Code step's program may see of the design: body("Lid") and sketch("Outline") (spec:
docs/fission180/dev/briefs/track-g2.md, part 1). No GUI code.

View      what one run may ask for: a body or a sketch by its name, as it is just before the step in the
          timeline, in the program's own coordinates. The program's process gets that one shape, never the design.
numbers   what a shape looks like, as some forty numbers that change when any corner, edge or face does. The step
          keeps them (SeenAs): it is computed again whenever something it is linked to (Seen) was, and runs its
          program only when the numbers are others. So opening and rebuilding a design run nothing.
follow    before every recompute (timeline_ops._resolve_patterns, as for a Combine's tools): the links go to the
          bodies' steps right before this one, a renamed body is renamed in the program too, and a step whose body
          is gone, or was moved with its component, is computed again.
"""

import ast
import json
import math

import FreeCAD as App

from . import bodies, log
from .i18n import tr, trn

LINKS, SEEN = "Seen", "SeenAs"
KINDS = ("body", "sketch")
# directions and wave lengths for numbers(): no two rows alike, so that no turn or mirror image of a pattern of holes
# gives the same sums
WAVES = ((0.731, 0.287, 0.113), (-0.219, 0.617, 0.353), (0.149, -0.431, 0.823), (0.0371, 0.0533, -0.0291),
         (0.00713, -0.00457, 0.00619), (-1.327, 0.911, 0.577))


class NotThere(ValueError):
    """What the program asks for is not there; the message says why."""


# -- what a shape looks like ---------------------------------------------------------------------------------
def numbers(shape):
    """Counts, lengths and sums of waves over the corners, the middles of the edges and points on the faces."""
    places = [(vertex.Point, 1.0) for vertex in shape.Vertexes]
    edges, faces = shape.Edges, shape.Faces
    length = 0.0
    for edge in edges:
        if edge.Degenerated:
            continue
        first, last = edge.FirstParameter, edge.LastParameter
        long = edge.Length
        length += long
        for part in (0.29, 0.5, 0.83):
            places.append((edge.valueAt(first + (last - first) * part), 1.0 + long))
    for face in faces:
        u0, u1, v0, v1 = face.ParameterRange
        kind = 2.0 + len(type(face.Surface).__name__)
        for part in (0.41, 0.77):
            places.append((face.valueAt(u0 + (u1 - u0) * part, v0 + (v1 - v0) * part), kind))
    found = [len(shape.Solids), len(faces), len(edges), len(shape.Vertexes), length]
    for a, b, c in WAVES:
        sines = cosines = 0.0
        for point, weight in places:
            turn = a * point.x + b * point.y + c * point.z
            sines += weight * math.sin(turn)
            cosines += weight * math.cos(turn)
        found += [sines, cosines]
    return [float("%.15g" % one) for one in found]


def alike(a, b):
    """The same shape? (The kernel's last digits may differ from one rebuild to the next.)"""
    if len(a) != len(b) or a[:4] != b[:4]:
        return False
    slack = 1e-7 * (1.0 + a[2] + abs(a[4]))
    return all(abs(x - y) <= slack for x, y in zip(a[4:], b[4:]))


# -- finding by name -------------------------------------------------------------------------------------------
def order_of(doc):
    from . import timeline_ops

    return {name: i for i, name in enumerate(timeline_ops.step_order(doc))}


def _sketches(doc):
    from . import timeline_ops

    return [o for o in doc.findObjects("Sketcher::SketchObject") if not timeline_ops.is_helper(o)]


def _called(obj, name):
    return name in (obj.Label, bodies.clear_name(obj))


def _choose(found, name, what, home):
    """The one of these objects the name means: with its component, in the step's own component, or the only one."""
    exact = [o for o in found if bodies.clear_name(o) == name]
    if len(exact) == 1:
        return exact[0]
    if len(found) > 1:
        from . import components

        near = [o for o in found if components.container_of(o) is home]
        if len(near) == 1:
            return near[0]
        named = ['"%s"' % bodies.clear_name(o) for o in found[:3]]
        if len(named) == 2:
            named = tr("{first} or {second}", first=named[0], second=named[1])
        else:
            named = tr("{first} or {second} or {third}", first=named[0], second=named[1], third=named[2])
        if what == "body":
            raise NotThere(trn("{n} bodies are called {name}. Write it with its component: {names}.",
                               "{n} bodies are called {name}. Write it with its component: {names}.",
                               len(found), name=name, names=named))
        raise NotThere(trn("{n} sketches are called {name}. Write it with its component: {names}.",
                           "{n} sketches are called {name}. Write it with its component: {names}.",
                           len(found), name=name, names=named))
    return found[0]


class View:
    """What a program sees, seen from a step (None: a new one, at the history marker). where: the program's origin in the
    design. known: the step's records, for something that has another name by now."""

    def __init__(self, doc, where, step=None, home=None, known=()):
        self.doc, self.where, self.step, self.home = doc, where, step, home
        self.known = {(one["kind"], one["name"]): one["object"] for one in known}
        self.asked = {}  # (kind, name) -> (record, what give() gave)
        self._order = self._users = None

    # -- the timeline --
    def order(self):
        if self._order is None:
            self._order = order_of(self.doc)
        return self._order

    def here(self):
        return len(self.order()) if self.step is None else self.order().get(self.step.Name, len(self.order()))

    def _used_up(self, body):
        """The step before this one that used the body up, or None."""
        if self._users is None:
            self._users = bodies.consumers(self.doc)
        user = self._users.get(body.Name)
        if user is None or user is self.step:
            return None
        lead = getattr(user, "Source", None)
        at = self.order().get(user.Name, self.order().get(getattr(lead, "Name", ""), -1))
        return user if at < self.here() else None

    def step_of(self, body):
        """The body's last step before this one: what it looks like here. None: not made yet."""
        from . import combine

        if self.step is None:
            found = body.Tip
        else:
            found = combine.wanted_step(self.step, body, list(self.order()))
        if found is None or found.Shape.isNull() or not found.Shape.Solids:
            return None
        return found

    # -- the names --
    def names(self, kind):
        """What there is by these names here (the dialog's list while typing)."""
        found = []
        for obj in bodies.present_bodies(self.doc) if kind == "body" else _sketches(self.doc):
            try:
                self._fits(kind, obj)
            except NotThere:
                continue
            found.append(obj)
        labels = [o.Label for o in found]
        return [o.Label if labels.count(o.Label) == 1 else bodies.clear_name(o) for o in found]

    def _fits(self, kind, obj):
        """The object to read for this body or sketch; NotThere when it is not there before the step."""
        name = obj.Label
        if kind == "sketch":
            if self.order().get(obj.Name, -1) >= self.here():
                raise NotThere(tr("The sketch {name} is made after this step in the timeline. Drag this step behind it.",
                                  name=name))
            if bodies.is_suppressed(obj) or getattr(obj, "Fission180RolledBack", False):
                raise NotThere(tr("The sketch {name} is suppressed.", name=name))
            return obj
        if self.step is not None and bodies.body_of(self.step) is obj and self.step.BaseFeature is None:
            raise NotThere(tr("The body {name} is what this step makes itself.", name=name))
        user = self._used_up(obj)
        if user is not None:
            raise NotThere(tr("The body {name} is not there any more: {step} used it up.", name=name, step=user.Label))
        if bodies.in_suppressed_component(obj):
            raise NotThere(tr("The body {name} is in a suppressed component.", name=name))
        found = self.step_of(obj)
        if found is None and any(bodies.is_suppressed(o) for o in obj.Group):
            raise NotThere(tr("The body {name} has no solid here: its steps are suppressed.", name=name))
        if found is None:
            told = tr("The body {name} has no solid before this step in the timeline.", name=name)
            raise NotThere(told if self.step is None
                           else told + " " + tr("Drag this step behind the one that makes it."))
        return found

    def find(self, kind, name):
        """(the body or sketch, the object to read)."""
        everyone = [b for b in bodies.list_bodies(self.doc) if not bodies.is_placeholder(b)] if kind == "body" \
            else _sketches(self.doc)
        found = [o for o in everyone if _called(o, name)]
        if not found:
            old = self.doc.getObject(self.known.get((kind, name), "") or "-")
            found = [o for o in everyone if o is old]
        there, why = [], None
        for obj in found:
            try:
                there.append((obj, self._fits(kind, obj)))
            except NotThere as exc:
                why = why or exc
        if there:
            obj = _choose([o for o, _ in there], name, kind, self.home)
            return obj, next(source for o, source in there if o is obj)
        if why is not None:
            raise why
        others = self.names(kind)
        name = name[:60]
        if others:
            told = tr("There is no body called {name} in the design.", name=name) if kind == "body" \
                else tr("There is no sketch called {name} in the design.", name=name)
            raise NotThere(told + " " + tr("There is: {names}.", names=", ".join(others[:12])))
        raise NotThere(tr("There is no body called {name} in the design, and no other either.", name=name)
                       if kind == "body" else
                       tr("There is no sketch called {name} in the design, and no other either.", name=name))

    # -- the shapes --
    def give(self, kind, name):
        """(kind of shape, the shape, its frame or None) in the program's coordinates. Raises NotThere."""
        if (kind, name) not in self.asked:
            obj, source = self.find(kind, name)
            made = _read(kind, source, self.where)
            record = {"kind": kind, "name": name, "object": obj.Name, "source": source.Name,
                      "at": _place_numbers(self.where, source), "numbers": made[3]}
            self.asked[kind, name] = (record, made[:3])
        return self.asked[kind, name][1]

    def seen_as(self, kind, name):
        return self.asked[kind, name][0]["numbers"]

    def records(self):
        return [record for record, _made in self.asked.values()]


def _place_of(source):
    """Where the source's own coordinates are in the design."""
    if source.TypeId == "Sketcher::SketchObject":
        return source.getGlobalPlacement()
    parent = source.getParentGeoFeatureGroup()
    return parent.getGlobalPlacement() if parent is not None else App.Placement()


def _place_numbers(where, source):
    return [round(v, 9) + 0.0 for v in where.inverse().multiply(_place_of(source)).toMatrix().A]


_READ = {}  # (design, object) -> (its shape, where, what _read gave): a program runs often while someone types


def _read(kind, source, where):
    key = (source.Document.Name, source.Name)
    at = _place_numbers(where, source)
    kept = _READ.get(key)
    if kept is not None and kept[0].isSame(source.Shape) and kept[1] == at:
        return kept[2]
    if kind == "body":
        shape = bodies.global_shape(source)
        if not where.isIdentity():
            shape.transformShape(where.inverse().toMatrix(), True)
        solids = shape.Solids
        shape = solids[0] if len(solids) == 1 else shape
        made = ("solid", shape, None, numbers(shape))
    else:
        made = _flat(source, where.inverse().multiply(_place_of(source)))
    if len(_READ) > 40:
        _READ.clear()
    _READ[key] = (source.Shape, at, made)
    return made


def _flat(sketch, frame):
    """The area a sketch encloses, in the sketch's own coordinates, with its frame; or its open line as a path."""
    from . import sketch_regions
    import Part

    faces = area(sketch_regions.profile_regions(sketch))
    if faces:
        shape = faces[0] if len(faces) == 1 else Part.makeCompound(faces)
        kind = "flat"
    else:
        edges = sketch_regions.sketch_edges(sketch, projected=False)
        chains = Part.sortEdges(edges) if edges else []
        if len(chains) != 1:
            raise NotThere(tr("The sketch {sketch} encloses no area: its lines do not close.", sketch=sketch.Label)
                           if edges else tr("The sketch {sketch} is empty.", sketch=sketch.Label))
        shape, kind = Part.Wire(chains[0]), "path"
    placed = shape.copy()
    placed.Placement = frame.multiply(placed.Placement)
    return kind, shape, frame, numbers(placed)


def area(regions):
    """The sketch's areas as a person means them: areas side by side are one, one within another is a hole in it,
    and one within the hole is there again."""
    import Part

    if len(regions) < 2:
        return list(regions)
    outer = [face.OuterWire.Edges for face in regions]
    group = list(range(len(regions)))
    by = {}
    for i, edges in enumerate(outer):
        for edge in edges:
            by.setdefault(edge.hashCode(), []).append((edge, i))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i

    for same in by.values():
        for edge, i in same:
            for other, j in same:
                if i < j and edge.isSame(other):
                    group[root(i)] = root(j)
    filled = [Part.Face(face.OuterWire) for face in regions]
    clusters = {}
    for i in range(len(regions)):
        clusters.setdefault(root(i), []).append(i)
    from .sketch_regions import inner_point

    found = []
    for name, members in clusters.items():
        point = inner_point(regions[members[0]])
        within = sum(1 for other, theirs in clusters.items() if other != name and point is not None
                     and any(filled[i].isInside(point, 1e-7, True) for i in theirs))
        if within % 2:
            continue
        faces = [regions[i] for i in members]
        if len(faces) == 1:
            found += faces
            continue
        from . import merge_faces

        found += merge_faces.refined(faces[0].fuse(faces[1:])).Faces
    return found


# -- what the step keeps ---------------------------------------------------------------------------------------
def ensure_properties(obj):
    if LINKS not in obj.PropertiesList:
        obj.addProperty("App::PropertyLinkListGlobal", LINKS, "Code", "What the program looks at", 4)
    if SEEN not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", SEEN, "Code", "What it looked like at the last run", 4 | 16)


def records_of(step):
    """What the program looked at in its last run."""
    from .code_run import number

    try:
        found = json.loads(getattr(step, SEEN, "") or "[]")
        return [one for one in found if one["kind"] in KINDS and isinstance(one["name"], str)
                and isinstance(one["object"], str) and isinstance(one["numbers"], list) and len(one["numbers"]) > 4
                and all(number(v) for v in one["numbers"]) and isinstance(one.get("source"), str)][:100]
    except Exception:
        return []


def keep(step, records):
    """Writes what a run looked at into the step, and the links to it."""
    text = json.dumps(records) if records else ""
    if getattr(step, SEEN, "") != text:
        setattr(step, SEEN, text)
    _link(step, records)


def _link(step, records):
    found = []
    for one in records:
        source = step.Document.getObject(one.get("source") or "-")
        if source is not None and source is not step and source not in found:
            found.append(source)
    if list(getattr(step, LINKS, None) or []) != found:
        setattr(step, LINKS, found)
        return True
    return False


def let_go(step, names):
    """Drops the links to these objects (they stay behind in the design the step was copied from)."""
    kept = [o for o in getattr(step, LINKS, None) or [] if o.Name not in names]
    if len(kept) != len(getattr(step, LINKS, None) or []):
        setattr(step, LINKS, kept)


def view_for(step, where):
    from . import components

    return View(step.Document, where, step, components.container_of(step), records_of(step))


def line_of(text, kind, name):
    """The line of the program that asks for it, or 0."""
    return next((node.lineno for node in _asking(text, kind) if node.args[0].value == name), 0)


def _asking(text, kind):
    """The calls body("...") of a program, their name written there in quotes. Nothing when the program has its own
    def or value of that name."""
    try:
        tree = ast.parse(text)
    except Exception:
        return []
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == kind or isinstance(node, ast.Name) \
                and node.id == kind and isinstance(node.ctx, ast.Store):
            return []
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == kind and node.args \
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            found.append(node)
    return found


def renamed(text, kind, old, new):
    """The program with the name of a body or sketch changed where it stands in quotes."""
    lines = text.split("\n")
    places = [node.args[0] for node in _asking(text, kind) if node.args[0].value == old]
    for one in sorted(places, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        if one.lineno != one.end_lineno:
            continue
        line = lines[one.lineno - 1].encode("utf-8")  # (ast counts bytes)
        said = '"%s"' % new.replace("\\", "\\\\").replace('"', '\\"')
        lines[one.lineno - 1] = (line[:one.col_offset] + said.encode("utf-8") + line[one.end_col_offset:]).decode("utf-8")
    return "\n".join(lines)


def follow_names(step):
    """A body or sketch that has another name now: the program says the new one. True when it changed."""
    from . import code_step

    records = records_of(step)
    text, changed = step.Code, False
    for one in records:
        obj = step.Document.getObject(one["object"])
        if obj is None or not bodies.alive(obj) or _called(obj, one["name"]):
            continue
        with_part = " (" in one["name"] and one["name"].endswith(")")
        new = bodies.clear_name(obj) if with_part else obj.Label
        other = renamed(text, one["kind"], one["name"], new)
        if other != text:
            text, one["name"], changed = other, new, True
    if changed:
        was = code_step.key_of(step.Code, code_step.values_of(step))
        same = step.MadeFrom == was
        step.Code = text
        setattr(step, SEEN, json.dumps(records))
        if same:  # (it says the same as before: nothing to run)
            step.MadeFrom = code_step.key_of(text, code_step.values_of(step))
    return changed


def follow(step, order):
    """Before a recompute: the names, and the links to what stands before the step now. True when it has to be computed."""
    records = records_of(step)
    if not records:
        return False
    follow_names(step)
    records = records_of(step)
    from . import code_step

    where = code_step.where_of(step)
    view = view_for(step, where)
    view._order = order
    touch = False
    for one in records:
        try:
            _obj, source = view.find(one["kind"], one["name"])
        except NotThere:
            touch = touch or "Invalid" not in step.State  # (computed once more, it says so in red)
            one["source"] = ""
            continue
        if source.Name != one.get("source") or _place_numbers(where, source) != one.get("at"):
            one["source"], touch = source.Name, True
    if touch:
        _link(step, records)
        step.touch()
    return touch


def resolve_all(doc):
    """follow() for every Code step that looks at something. Never raises."""
    try:
        steps = [o for o in doc.Objects if getattr(o, SEEN, "")]
        if not steps:
            return False
        order = order_of(doc)
    except Exception:
        return False
    changed = False
    for step in steps:
        try:
            if not bodies.is_suppressed(step):
                changed = follow(step, order) or changed
        except Exception as exc:
            log("code: %s keeps what it looked at (%s)" % (step.Name, exc))
    return changed


def rests_on(step):
    """Names of what the step cannot be dragged before: the sketches, and the first solid step of each body."""
    from . import timeline_ops

    found = set()
    for one in records_of(step):
        obj = step.Document.getObject(one["object"])
        if obj is None:
            continue
        if one["kind"] == "sketch":
            found.add(obj.Name)
            continue
        first = next((o for o in obj.Group if timeline_ops._is_solid_step(o) and timeline_ops._is_step(o)), None)
        if first is not None and first is not step:
            found.add(first.Name)
    return found
