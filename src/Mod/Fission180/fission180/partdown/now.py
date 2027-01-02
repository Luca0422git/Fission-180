# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an imported Partdown design looks like now, line by line of its files, and one number of it changed (no Qt).

read(doc, plan, told) gives merge.compare() its `now`: which lines are still there, what the numbers of the sketches,
steps and joints are, what is suppressed, and what was built on them by hand. Numbers that cannot be read back are left
out; they count as unchanged. put() writes one number of a step or a parameter, sketch() the numbers of a sketch."""

import json
import math
import zlib

import FreeCAD as App
import Part

from .. import log
from . import follow, merge, rims, sized, sketches, store, values
from .store import KEY  # noqa: F401 (build.py takes it from here)
from ..i18n import tr

ROLE = {"xy": "XY_Plane", "xz": "XZ_Plane", "yz": "YZ_Plane"}
QUIET = ("frame", "datum", "tolerance")  # lines that make no step
CURVES = "Fission180PartdownCurves"  # of a sketch: the ids of the curves that were drawn from the file, in order
NEAR = 1e-7
SETTINGS = ("App::PropertyEnumeration", "App::PropertyBool")
NO_SETTING = ("Visibility", "Suppressed", "Refine", "ShowInTree", "Fission180Timeline")


def objects(doc, ids=None):
    """{key: the object that an import made for it}. (A copy that somebody made of one has the mark too: `ids`, the
    numbers of the import's own objects, or else the first one it is.)"""
    return store.by_key(doc, ids)


# ---- reading


def read(doc, plan, told, tell=None):
    """`told`: what the import kept (store.read). tell(text): before each part."""
    from .. import joints, parameters

    ids = store.ids_of(told)
    names, forms = told.get("names") or {}, told.get("forms") or {}
    known = {row["name"]: row for row in parameters.user_rows(doc)}
    made, out = objects(doc, ids), {}
    hands = ByHand(doc, ids)
    for part in plan["parts"]:
        if tell is not None:
            tell(part["title"])
        body = made.get(part["id"])
        home = home_of(body)
        home = None if home is made.get("#tools") else home  # (what only cuts others has no component of its own)
        out[part["id"]] = {"there": body is not None, "stood_on_by": hands.on_part(body),
                           "values": _dressed(told, part["id"], home, body)}  # fmt: skip
        for param in part["params"]:
            new = (names.get(part["id"], {}).get(param["id"]) or [param["id"]])[0]
            row = known.get(new)
            out[param["key"]] = {"there": row is not None, "values": {} if row is None else {"value": float(row["value"])}}
        built = part["steps"] if part.get("stop_at") is None else part["steps"][: part["stop_at"]]
        for step in built:
            if step["op"] in QUIET or step.get("off"):
                continue
            obj = made.get(step["key"])
            here = out[step["key"]] = {"there": obj is not None}
            if obj is None:
                continue
            here["off"] = bool(getattr(obj, "Suppressed", False))
            here["stood_on_by"] = hands.on(obj)
            here["formed"] = forms.get(step["key"]) not in (None, form(obj))
            try:
                here["values"] = _sketch_values(obj, step) if step["op"] == "sketch" else _step_values(obj, step, made)
            except Exception as exc:
                log("partdown: the numbers of %s cannot be read: %s" % (obj.Label, exc))
    for assembly in plan["assemblies"]:
        home = next((made[u["key"]] for a in plan["assemblies"] for u in a["uses"]
                     if u.get("assembly") == assembly["id"] and u["key"] in made and not u["mirror"]), None)  # fmt: skip
        out[assembly["id"]] = {"values": _dressed(told, assembly["id"], home, None)}
        for line in assembly["uses"]:
            if not line.get("off"):
                obj = made.get(line["key"])
                out[line["key"]] = {"there": obj is not None, "stood_on_by": hands.on_part(obj)}
        for line in assembly["joints"]:
            if line.get("off"):
                continue
            obj = made.get(line["key"])
            here = out[line["key"]] = {"there": obj is not None}
            if obj is None:
                continue
            here["stood_on_by"] = hands.on(obj)
            try:
                here["values"] = _joint_values(joints, obj, line)
            except Exception as exc:
                log("partdown: the range of %s cannot be read: %s" % (obj.Label, exc))
    return out


def home_of(obj):
    """The component a body is in; a component itself."""
    from .. import components

    if obj is None or components.is_component(obj):
        return obj
    return components.component_of(obj)


def dress(home, body):
    """What a part looks like and is called: {"title", "color", "material"}."""
    from .. import appearance

    whose = home if home is not None else body
    out = {"title": whose.Label if whose is not None else None}
    if body is not None:
        look = appearance.get(body)["body"]
        out["color"] = appearance.hex_color(look).lower() if look else None
        out["material"] = _material(body)
    return out


def _material(body):
    """The name of a body's material, None for the default one. By name: one that Fission's list does not have is made
    anew on every computer, with another key, and the body keeps its name where it is not there at all."""
    from .. import material

    row = material.entry(material.key_of(body))
    if row is not None:
        return row["label"]
    try:
        return json.loads(getattr(body, material.USER_PROP, "") or "{}").get("name")
    except ValueError:
        return None


def _dressed(told, name, home, body):
    """What of a part's title, colour and material a person changed since the import."""
    was, out = (told.get("was") or {}).get(name), {}
    if not was or (home is None and body is None):
        return out
    for word, value in dress(home, body).items():
        if word in was and value != was[word]:
            out[word] = value or "none"
    return out


def form(obj):
    """What of a step is no number, in a few characters: when it is another one, a person did more than give it new
    numbers (drew in a sketch, chose another extent)."""
    if obj.isDerivedFrom("Sketcher::SketchObject"):
        curves, held = follow.more(obj)
        return "%d/%d" % (obj.GeometryCount - curves, obj.ConstraintCount - held)
    said = []
    for prop in sorted(obj.PropertiesList):
        if prop not in NO_SETTING and obj.getTypeIdOfProperty(prop) in SETTINGS:
            said.append("%s=%s" % (prop, getattr(obj, prop)))
    return "%08x" % zlib.crc32(";".join(said).encode("utf-8"))


class ByHand:
    """The steps, joints, bodies and components of a design that this import did not make, and what of the import's
    they are in or stand on."""

    def __init__(self, doc, ids):
        from .. import joints, timeline_ops

        self.found = {}  # {name of an object of the import: [objects made by hand]}
        for obj in [o for o, _body in timeline_ops.steps(doc)] + joints.joints(doc):
            if obj.ID in ids:
                continue
            bases = [doc.getObject(n) for n in timeline_ops.uses(obj)] + picked(obj)
            if joints.is_joint(obj):
                bases += [joints.part1(obj), joints.part2(obj)]
            around = obj.getParentGeoFeatureGroup()
            while around is not None:
                bases.append(around)
                around = around.getParentGeoFeatureGroup()
            for base in bases:
                if base is not None and base.ID in ids:
                    mine = self.found.setdefault(base.Name, [])
                    if obj not in mine:
                        mine.append(obj)

    def on(self, obj):
        return [o.Label for o in self.found.get(obj.Name, ())]

    def on_part(self, obj):
        """On a component or a body, or on anything in it."""
        if obj is None:
            return []
        out = self.on(obj)
        for inner in getattr(obj, "Group", ()):
            out += [label for label in self.on_part(inner) if label not in out]
        return out


def picked(obj):
    """The steps whose edges or faces a step names (a fillet, a chamfer, Press Pull: the step before it)."""
    from .. import timeline_ops

    return [o for prop, kind in timeline_ops._link_props(obj) if prop != "BaseFeature" and "Sub" in kind
            for o in timeline_ops._objects_in(getattr(obj, prop))]  # fmt: skip


def _joint_values(joints, obj, line):
    """The range of a joint, and where it stands."""
    out, limits, stands = {}, joints.limits(obj), joints.value(obj)
    slides = "x" if line["kind"] == "pin_slot" else "z"
    for ours, theirs, at in (("angle", "turn", stands[0]), ("slide", slides, stands[1])):
        if theirs not in merge.JOINTS.get(line["kind"], ()) or at is None:
            continue
        low, high = limits[ours]["min"], limits[ours]["max"]
        out["limits." + theirs] = [-math.inf if low is None else low, math.inf if high is None else high]
        if ours == "angle":  # (a whole turn more is the same place)
            wanted = values.number(line["at"].get(theirs, 0.0))
            at = wanted + (at - wanted + 180.0) % 360.0 - 180.0
        out["at." + theirs] = at
    return out


def _step_values(obj, step, made):
    out = {}
    for path, (get, _set) in _handles(obj, step, made).items():
        value = get()
        if value is not None:
            out[path] = value
    return out


def _handles(obj, step, made):
    """{path: (read, write)} of the numbers of a step that Fission's own step has too. write(value, formula)."""
    op = step["op"]
    if step.get("wrap"):
        return {word: _prop(obj, "Depth") for word in ("height", "depth") if step.get(word) is not None}
    if op in ("extrude", "cut") and step.get("sketch") and not step.get("axis"):
        return _extrude_handles(obj, step, made)
    if op in ("fillet", "chamfer"):
        from .build_rounds import size_names

        return {path: _props(obj, names) for path, names in size_names(obj, step).items()}
    if op == "offset":
        return {"by": _prop(obj, "Distance")}
    if op == "import":
        return _import_handles(obj, step, made)
    if op == "shell":
        return {"wall": _shell_handle(obj)}
    if op in ("repeat", "spin"):
        return _pattern_handles(obj, step)
    if op == "hole":
        return _hole_handles(obj, step)
    return {}


def _import_handles(obj, step, made):
    """Where the first step of a part was moved to and how large it was made (build_import.put). What cuts or joins
    with it has these numbers in a hidden body, which other lines may share."""
    from .. import move, scale

    told, out = step.get("import") or {}, {}
    origin, place = told.get("origin"), told.get("origin")
    if isinstance(place, dict):
        origin = place["place"]["origin"]
    moved = made.get(step["key"] + ".moved")
    if moved is None and not isinstance(place, dict):
        moved = obj
    if origin is not None and moved is not None and move.is_move(moved) and not move.is_copy(moved):
        keys = ("dx", "dy", "dz")

        def get():
            options = move.read(moved)[0]
            return [-float(options[key]) for key in keys] if options["move_type"] == "free" else None

        def put(numbers, formulas):
            options, steps = move.read(moved)
            options["expressions"] = {key: "-(%s)" % text for key, text in zip(keys, formulas) if text}
            options.update({key: -number for key, number in zip(keys, numbers)})
            move.build(options, steps)

        out["import.origin.place.origin" if isinstance(place, dict) else "import.origin"] = (get, put)
    if told.get("scale") is not None and scale.is_scale(obj):
        uniform = not isinstance(told["scale"], list)

        def get_size():
            options = scale.read_options(obj)
            if options["uniform"] != uniform:
                return None
            return options["factor"] if uniform else options["factors"]

        def put_size(number, formula):
            base, point, options, _texts = scale.read(obj)
            if uniform:
                scale.apply(obj, base, point, dict(options, factor=number), {"factor": formula or ""})
            else:
                scale.apply(obj, base, point, dict(options, factors=number), dict(zip("xyz", [text or "" for text in formula])))

        out["import.scale"] = (get_size, put_size)
    return out


def _prop(obj, prop, factor=1.0):
    def get():
        value = getattr(obj, prop)
        return float(getattr(value, "Value", value)) * factor

    def put(value, formula):
        _bind(obj, prop, formula if factor > 0 or not formula else "-(%s)" % formula)
        if not formula:
            setattr(obj, prop, value * factor)

    return get, put


def _props(obj, names):
    """One number of the file that all these properties have; for a list of such names, as many numbers."""
    if isinstance(names, list):
        rows = [_props(obj, name) for name in names]

        def put_all(numbers, formulas):
            for (_get, write), number, text in zip(rows, numbers, formulas):
                write(number, text)

        def get_all():
            found = [read() for read, _put in rows]
            return None if None in found else found

        return get_all, put_all
    each = [_prop(obj, name) for name in names]

    def put(value, formula):
        for _get, write in each:
            write(value, formula)

    def get():
        found = [read() for read, _put in each]
        return found[0] if max(found) - min(found) < 1e-9 else None  # (made different by hand: no longer one number)

    return get, put


def _bind(obj, path, formula):
    from .. import parameters, parameters_core

    if formula:
        parameters.set_expression(obj, path, parameters_core.to_freecad(formula, parameters.user_names(obj.Document)))
    elif path in dict(obj.ExpressionEngine) or "." + path in dict(obj.ExpressionEngine):
        parameters.set_expression(obj, path, None)


def _extrude_handles(obj, step, made):
    from .. import extrude

    sketch = made.get(step["key"].rpartition("#")[0] + "#" + step["sketch"])
    if sketch is None:
        return {}
    side = (1.0 if extrude.fusion_side(sketch) > 0 else -1.0) * (-1.0 if step["op"] == "cut" else 1.0)
    side *= -1.0 if step.get("down") else 1.0

    def handle(key, sign):
        def get():
            options = extrude.read(obj)[1]
            if key == "distance" and options["extent"] != "distance":
                return None
            return options[key] * sign if sign else abs(options[key])

        def put(value, formula):
            profiles, options = extrude.read(obj)
            options[key] = value * (sign or 1.0)
            options["expressions"].pop(key, None)
            if formula:
                options["expressions"][key] = "-(%s)" % formula if sign and sign < 0 else formula
            extrude.update(obj, profiles, options)

        return get, put

    out = {}
    for word in ("height", "depth"):
        if step.get(word) is not None:
            out[word] = handle("distance", 0.0 if step.get("both") else side)
    if step.get("from"):
        out["from"] = handle("start_offset", side)
    if step.get("draft"):
        out["draft"] = handle("taper", -1.0)
    return out


def _shell_handle(obj):
    from .. import shelling

    def get():
        return shelling.read(obj)[2]["inside"]

    def put(value, formula):
        base, names, options, formulas = shelling.read(obj)
        options["inside"], formulas["inside"] = value, formula or ""
        shelling.update(obj, base, names, options, formulas)

    return get, put


def _pattern_handles(obj, step):
    from .. import pattern

    def handle(key, factor=1.0):
        def get():
            return float(pattern.read(obj)[1][key]) * factor

        def put(value, formula):
            kind, options = pattern.read(obj)
            options[key] = int(round(value)) if key == "quantity" else value / factor
            texts = options.setdefault("expressions", {})
            texts.pop(key, None)
            if formula:
                texts[key] = formula if factor == 1.0 else "(%s) * %r" % (formula, 1.0 / factor)
            pattern.build(kind, options, feature=obj)

        return get, put

    out = {"count": handle("quantity")}
    if step["op"] == "spin" and step.get("step"):
        gaps = max(1.0, values.number(step["count"]) - 1.0)
        out["step"] = handle("angle", 1.0 / gaps)
    return out


def _hole_handles(obj, step):
    from .. import hole

    out = {}
    if step.get("thread"):
        return out
    for word, key in (("depth", "depth"), ("counterbore_d", "cbore_diameter"), ("counterbore_depth", "cbore_depth"),
                      ("countersink_d", "csink_diameter"), ("countersink_angle", "csink_angle"), ("point", "drill_angle"),
                      ("d", "diameter")):  # fmt: skip
        if step.get(word) is None:
            continue

        def get(key=key):
            return float(hole.read(obj)[key])

        def put(value, formula, key=key):
            options = hole.read(obj)
            options[key] = value
            texts = dict(options.get("expressions") or {})
            texts.pop(key, None)
            if formula:
                texts[key] = formula
            options["expressions"] = texts
            hole.apply(obj, options)

        out[word] = (get, put)
    return out


def put(obj, step, made, path, num, names):
    """One number of a step written; False when this step has no such number of its own."""
    found = _handles(obj, step, made).get(path)
    if found is None:
        return False
    unit = "deg" if path in merge.ANGLES else "" if path in ("count", "import.scale") else "mm"
    if isinstance(num, list):
        found[1]([values.number(n) for n in num], [names.text(n, unit) for n in num])
    else:
        found[1](values.number(num), names.text(num, unit))
    return True


# ---- sketches


def remember(sketch, drawing):
    """Which curves of the sketch are the file's."""
    from .. import bodies

    ids = [sketch.getGeometryId(drawing.where[k]) for k in range(len(drawing.curves))]
    bodies.add_prop(sketch, "App::PropertyString", CURVES, "Fission180")
    even = all(b - a == 1 for a, b in zip(ids, ids[1:]))
    setattr(sketch, CURVES, json.dumps([ids[0], len(ids)] if even else ids + [0]))


def drawn_ids(sketch):
    """The ids of the curves that were drawn from the file, in order."""
    told = json.loads(getattr(sketch, CURVES, "") or "[]")
    return list(range(told[0], told[0] + told[1])) if len(told) == 2 else told[:-1]


def _curves(sketch):
    """[the number of each drawn curve in the sketch now, or None when it is gone]."""
    ids = drawn_ids(sketch)
    where = {sketch.getGeometryId(i): i for i in range(sketch.GeometryCount)}
    return [where.get(i) for i in ids]


class _Places:
    """The points of a drawn sketch as it is now, by the names the Drawing gave them."""

    def __init__(self, sketch, curves):
        self.sketch, self.curves = sketch, curves
        self.geometry = sketch.Geometry
        self.helpers = {}
        for c in sketch.Constraints:
            if c.Type == "InternalAlignment":
                kind = "fit" if isinstance(self.geometry[c.First], Part.Point) else "pole"
                self.helpers.setdefault((kind, c.Second), set()).add(c.First)

    def helper(self, kind, geo, i):
        found = sorted(self.helpers.get((kind, geo), ()))
        return found[i] if -len(found) <= i < len(found) else None

    def index(self, place):
        """(number of the curve, point of it) of a place, or None."""
        if place == sketches.ORIGIN:
            return -1, 1
        if place[0] == "axis":
            return place[1], 0
        k = place[1] if place[0] in ("fit", "pole") else place[0]
        geo = self.curves[k] if k < len(self.curves) else None
        if geo is None:
            return None
        if place[0] in ("fit", "pole"):
            helper = self.helper(place[0], geo, place[2])
            return None if helper is None else (helper, 1 if place[0] == "fit" else 3)
        return geo, place[1]

    def at(self, place):
        found = self.index(place)
        if found is None:
            return None
        p = self.sketch.getPoint(*found)
        return [p.x, p.y]


def _drawing(step):
    return sketches.Drawing(None, step, lambda num, unit="mm": None, plain=True).lay_out()


def _sketch_values(sketch, step):
    out = {}
    if step["plane"]["on"] in ROLE:
        out["plane.at"] = sketch.AttachmentOffset.Base.z
    curves = _curves(sketch)
    if not curves or None in curves:
        return out
    drawing = _drawing(rims.whole(sketch, step))
    if len(drawing.curves) != len(curves):
        return out
    places = _Places(sketch, curves)
    for shape in step["shapes"]:
        found = drawing.plan.made.get(shape["id"])
        if not found or "of" in shape or found[0].drawn is None:
            continue
        for path, value in _shape_values(shape, found[0], places):
            if value is not None:
                out["shapes.%s.%s" % (shape["id"], path)] = value
    return out


def _shape_values(shape, loop, places):
    kind, drawn = shape["kind"], loop.drawn
    if loop.sizes is not None:
        yield from sized.read(shape, loop, places)
        return

    def curve(k):
        return places.geometry[places.curves[drawn["curves"][k]]]

    if kind == "circle":
        yield "center", places.at(drawn["center"])
        yield ("r", curve(0).Radius) if "r" in shape else ("d", 2.0 * curve(0).Radius)
    elif kind == "spline":
        for i in range(len(shape["points"])):
            yield "points.%d" % i, places.at(("fit", drawn["curves"][0], i))
    elif kind == "polygon" and len(loop.corners) == len(shape["points"]):
        for i in range(len(shape["points"])):
            yield "points.%d" % i, places.at(drawn["starts"][i])
    elif kind == "path":
        last = len(shape["pieces"]) - 1
        for k, piece in enumerate(shape["pieces"]):
            many = len(piece.get("points", ())) - 1
            if not k:
                yield "pieces.0." + ("points.0" if many > 0 else "from"), places.at(drawn["starts"][0])
            for i in range(1, many):
                yield "pieces.%d.points.%d" % (k, i), places.at(("fit", drawn["curves"][k], i))
            if k < last and not piece.get("closing"):
                yield "pieces.%d.%s" % (k, "points.%d" % many if many > 0 else "to"), places.at(drawn["starts"][k + 1])


def sketch(obj, step, names, before=None):
    """The numbers of a sketch as `step` has them (the same shapes as when it was drawn): its curves are moved, its
    dimensions get the new values or formulas. before: the step as it was; what is the same in both is not touched.
    What a person drew into it stays. Raises SketchError when its curves are not all there."""
    from .. import parameters, sketch_fit_points

    step, before = rims.whole(obj, step), before and rims.whole(obj, before)
    plane, old_plane = step["plane"], (before or {}).get("plane")
    if plane["on"] in ROLE and plane != old_plane:
        at = plane.get("at") or 0.0
        text = names.text(at, "mm")
        _bind(obj, "AttachmentOffset.Base.z", text)
        if not text:
            obj.AttachmentOffset = App.Placement(App.Vector(0, 0, values.number(at)), App.Rotation())
    curves = _curves(obj)
    drawing = sketches.Drawing(None, step, names.text, plain=True).lay_out()
    if None in curves or len(curves) != len(drawing.curves):
        raise sketches.SketchError(tr("some of its curves are not there any more, or it needs others."))
    old = sketches.Drawing(None, before, names.text, plain=True).lay_out() if before is not None else None
    if old is not None and (len(old.curves), len(old.held)) != (len(drawing.curves), len(drawing.held)):
        old = None
    moved = {}
    for k, (geo, (new, _aside)) in enumerate(zip(curves, drawing.curves)):
        if not follow._same(obj.Geometry[geo], new) and (old is None or not follow._same(old.curves[k][0], new)):
            moved[geo] = new
    if moved:
        sketch_fit_points.put(obj, moved)
    follow.hold_anew(obj, drawing, curves)
    places = _Places(obj, curves)
    found = {}
    for i, c in enumerate(obj.Constraints):
        found.setdefault((c.Type, c.First, c.FirstPos, c.Second, c.SecondPos), i)
        if c.Name:
            found.setdefault(c.Name, i)
    engine = {path.lstrip(".") for path in parameters.expressions_of(obj)}
    for k, (kind, spots, value, name, formula) in enumerate(drawing.held):
        if value is None:
            continue
        if old is not None and old.held[k][4] == formula and old.held[k][2] is not None and abs(old.held[k][2] - value) <= NEAR:
            continue
        at = [places.index(p) for p in spots]
        if None in at:
            continue
        first, second = at[0], at[1] if len(at) > 1 else (-2000, 0)
        i = found.get(name) if name else None
        if i is None:
            i = found.get((kind, *first, *second), found.get((kind, first[0], 0, *second)))
        if i is None:
            continue
        path = "Constraints[%d]" % i
        if formula:
            _bind(obj, path, formula)
        elif path in engine:
            parameters.set_expression(obj, path, None)
        if not formula and abs(obj.Constraints[i].Value - value) > NEAR:
            obj.setDatum(i, sized.quantity(kind, value))
    obj.recompute()
    if "Invalid" in list(obj.State):
        raise sketches.SketchError(tr("the sketch cannot be solved with these numbers."))
    drawing.where = curves
    follow.attach(obj, step, drawing, names)
