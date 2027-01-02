# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a list of edits in plain words done to a visit's cage (no Qt, no FreeCAD): what the AI
connector's create_form and edit_form send. The tools are the dialogs' own (form_tools.TOOLS), so an
edit does what the same clicks do; only what the mouse does in Edit Form has edits of its own:

    {"do": "move", "pick": ..., "by": [x, y, z] | "out": mm | "to": {"z": 12}, "turn": [rx, ry, rz],
     "scale": 1.2 | [x, y, z], "about": [x, y, z], "soft": mm}
    {"do": "pull_out", "pick": {"faces" | "edges": ...}, "by" | "out", "turn", "scale"}
    {"do": "reach", "through": [[place on the form, place it shall go through], ...]}
    {"do": "brush", "kind": "inflate", "path": [place, ...], "size": mm, "strength": %}: a stroke of Sculpt

Any other edit is a tool's name in small letters (box, bridge, mirror_duplicate...) with its rows by
their names. Things are picked by where they are on the smooth surface, since every edit may number
them anew: resolve() says how."""

import math
import re

import numpy as np

from . import form_analysis, form_cage as fc, form_create as create, form_edit
from . import form_pick, form_subdiv as fs, form_symmetry as symmetry
from . import form_tools as ft

# (what this file says is for the AI connector and for scripts: it stays English)
# no-tr: begin
FormError = fc.FormError
KINDS = ("faces", "edges", "points")
OWN = ("move", "pull_out", "reach", "brush")
FAR = 0.35  # of the form's size: a place further off than this means nothing there
RULES = ("box", "facing", "within", "all", "loop", "ring", "rim", "around", "near", "count")


def snake(text):
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(text))
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def names():
    """{an edit's name: the tool's key}."""
    ft.load()
    return {snake(key): key for key, *_ in ft.ENTRIES if key in ft.TOOLS}


# -------------------------------------------------------------------- where things are
class Places:
    """Where the cage's points, edges and faces lie on the smooth surface, and where they look."""

    def __init__(self, cage):
        self.cage = cage
        made = fs.Refined(cage, 1)
        count, corners = len(cage.points), made.points[made.quads]
        self.points = made.points[:count]
        self.edge_names = list(cage.edges())
        lines = [made.points[made.lines[e]] for e in self.edge_names]
        self.edges = np.array([line[len(line) // 2] for line in lines]).reshape(-1, 3)
        ways = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
        self.ways = {
            k: np.zeros((n, 3)) for k, n in (("faces", len(cage.faces)), ("points", count))
        }
        np.add.at(self.ways["faces"], made.source, ways)
        self.ways["faces"] /= np.maximum(np.linalg.norm(self.ways["faces"], axis=1), 1e-300)[
            :, None
        ]
        middle = np.zeros((len(cage.faces), 3))
        np.add.at(middle, made.source, corners.mean(axis=1))
        middle /= np.bincount(made.source, minlength=len(cage.faces))[:, None]
        # (the place on the surface nearest to the middle of the face's small ones)
        far = np.linalg.norm(corners - middle[made.source][:, None], axis=2)
        self.faces, least = middle.copy(), np.full(len(cage.faces), np.inf)
        for q, f in enumerate(made.source.tolist()):
            k = int(far[q].argmin())
            if far[q, k] < least[f] - 1e-9:
                least[f], self.faces[f] = far[q, k], corners[q, k]
        for f, face in enumerate(cage.faces):
            self.ways["points"][list(face)] += self.ways["faces"][f]
        self.ways["edges"] = np.array(
            [sum(self.ways["faces"][f] for f in there) for there in cage.edges().values()]
        ).reshape(-1, 3)
        for kind in ("points", "edges"):
            size = np.maximum(np.linalg.norm(self.ways[kind], axis=1), 1e-300)
            self.ways[kind] = self.ways[kind] / size[:, None]
        self.size = float(np.ptp(self.points, axis=0).max()) if count else 0.0

    def of(self, kind):
        return getattr(self, kind)

    def name(self, kind, i):
        return self.edge_names[i] if kind == "edges" else int(i)

    def nearest(self, kind, place, what):
        rows = self.of(kind)
        place = np.asarray(place, dtype=float)
        far = np.linalg.norm(rows - place, axis=1)
        i = int(far.argmin())
        if kind == "edges":  # (anywhere along an edge; at a corner the one whose middle is nearest)
            ends = self.points[np.array(self.edge_names)]
            along = np.minimum(
                _off_line(place, ends[:, 0], rows), _off_line(place, rows, ends[:, 1])
            )
            i = int((along + 1e-3 * far).argmin())
            far = along
        if far[i] > FAR * self.size + 1e-9:
            raise FormError(
                "%s: nothing of the form is near %s (the nearest %s is at %s)."
                % (what, spot(place), kind[:-1], spot(rows[i]))
            )
        return self.name(kind, i)


def _off_line(place, a, b):
    """The distance of a place from each of the lines a - b."""
    way = b - a
    t = ((place - a) * way).sum(axis=1) / np.maximum((way * way).sum(axis=1), 1e-300)
    return np.linalg.norm(a + np.clip(t, 0, 1)[:, None] * way - place, axis=1)


def spot(place):
    return "(%s)" % ", ".join("%g" % (round(float(x), 2) + 0.0) for x in place)


def _is_place(value):
    return (isinstance(value, (list, tuple)) and len(value) == 3
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in value))  # fmt: skip


def resolve(cage, pick, last=None, places=None, what="pick"):
    """{"faces": [...], "edges": [...], "points": [...], "bodies": [...]} from a pick in words:
    "last"                         what the edit before left picked
    {"faces": [place, ...]}        the face nearest to each [x, y, z] (edges, points the same); a whole
                                   number is taken as get_form's number (edges: [a, b])
    {"faces": rule}                "all", or {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z],
                                   "within": 45 degrees, "near": place, "count": n} together
    {"edges": {"loop": place}}     the whole line through the edge there; "ring": the edges beside it
                                   across the faces; "rim": the open rim there; "around": a rule or
                                   places of faces: the outline of those faces
    {"bodies": [place, ...]}       the body there; "all" """
    out = {kind: [] for kind in (*KINDS, "bodies")}
    if pick is None:
        return out
    if pick == "last":
        if not last or not any(last.get(k) for k in KINDS):
            raise FormError("%s: nothing is picked from the edit before." % what)
        return dict(out, **{k: list(last.get(k, ())) for k in KINDS})
    if not isinstance(pick, dict) or set(pick) - set(out):
        raise FormError(
            '%s is "last" or an object of faces, edges, points or bodies, like {"faces": [[10, 0, 5]]}.'
            % what
        )
    places = places or Places(cage)
    for kind, wanted in pick.items():
        name = "%s.%s" % (what, kind)
        if kind == "bodies":
            pieces = cage.bodies()
            if wanted == "all":
                out[kind] = pieces
                continue
            for place in _rows(wanted, name):
                f = places.nearest("faces", place, name)
                piece = next(p for p in pieces if f in p)
                if piece not in out[kind]:
                    out[kind].append(piece)
        elif wanted == "all" or isinstance(wanted, dict):
            out[kind] = _by_rule(places, kind, {"all": True} if wanted == "all" else wanted, name)
        else:
            for one in _rows(wanted, name):
                new = _one(places, kind, one, name)
                if new not in out[kind]:
                    out[kind].append(new)
    return out


def _rows(wanted, name):
    if _is_place(wanted):
        return [wanted]
    if not isinstance(wanted, (list, tuple)) or not wanted:
        raise FormError("%s is a list of places [x, y, z]." % name)
    return wanted


def _one(places, kind, one, name):
    cage = places.cage
    if _is_place(one):
        return places.nearest(kind, one, name)
    if kind == "edges" and isinstance(one, (list, tuple)) and len(one) == 2:
        e = fc.edge(int(one[0]), int(one[1]))
        if e in cage.edges():
            return e
    elif isinstance(one, int) and not isinstance(one, bool) and kind != "edges":
        if 0 <= one < len(places.of(kind)):
            return one
    raise FormError("%s: %s is no place [x, y, z] and no number of the form." % (name, one))


def _by_rule(places, kind, rule, name):
    if set(rule) - set(RULES) or not rule:
        raise FormError("%s takes %s." % (name, ", ".join(RULES)))
    cage = places.cage
    if "around" in rule:
        if kind != "edges":
            raise FormError("%s: around is for edges." % name)
        some = resolve(cage, {"faces": rule["around"]}, None, places, name + ".around")["faces"]
        some = set(some)
        return [e for e, there in cage.edges().items() if sum(f in some for f in there) == 1]
    for way in ("loop", "ring", "rim"):
        if way in rule:
            if kind != "edges":
                raise FormError("%s: %s is for edges." % (name, way))
            if way == "rim":
                return _rim(places, rule[way], name)
            start = places.nearest(kind, rule[way], name)
            return (form_pick.loop if way == "loop" else form_pick.ring)(cage, start)
    rows, ok = places.of(kind), np.ones(len(places.of(kind)), dtype=bool)
    if "box" in rule:
        box = np.array(rule["box"], dtype=float).ravel()
        if len(box) != 6:
            raise FormError("%s.box is [x0, y0, z0, x1, y1, z1]." % name)
        low, high = np.minimum(box[:3], box[3:]), np.maximum(box[:3], box[3:])
        near = 1e-6 * max(places.size, 1e-3)
        ok &= ((rows >= low - near) & (rows <= high + near)).all(axis=1)
    if "facing" in rule:
        way = create._unit(rule["facing"], "%s.facing has no direction." % name)
        ok &= (
            places.ways[kind] @ way
            >= math.cos(math.radians(float(rule.get("within", 45.0)))) - 1e-9
        )
    found = np.nonzero(ok)[0]
    if "near" in rule:
        far = np.linalg.norm(rows[found] - np.array(rule["near"], dtype=float), axis=1)
        found = found[np.argsort(far, kind="stable")][: int(rule.get("count", 1))]
    if not len(found):
        raise FormError("%s: no %s of the form is there." % (name, kind[:-1]))
    if "count" in rule and len(found) != int(rule["count"]):
        raise FormError("%s: %d are there, not %d." % (name, len(found), int(rule["count"])))
    return [places.name(kind, i) for i in found]


def _rim(places, place, name):
    cage = places.cage
    rim = cage.rim()
    if not rim:
        raise FormError("%s: the form is closed, it has no open rim." % name)
    middles = places.points[np.array(rim)].mean(axis=1)
    e = rim[int(np.linalg.norm(middles - np.array(place, dtype=float), axis=1).argmin())]
    near = {}
    for a, b in rim:
        near.setdefault(a, []).append((a, b))
        near.setdefault(b, []).append((a, b))
    out, todo = [], [e]
    while todo:
        e = todo.pop()
        if e not in out:
            out.append(e)
            todo += near[e[0]] + near[e[1]]
    return sorted(out)


# -------------------------------------------------------------------- lengths given as a text
_PLAIN = ("turn", "scale", "facing", "within", "count", "normal", "direction", "do")  # (no lengths)


def lengths_read(edits, read):
    """The edits with every length given as a text ("2 in", "1 1/2 in", "38 mm") made mm by `read`, as in
    the other tools of the connector: rows in mm, moves and places. What is no length stays."""
    there = names()

    def walk(value, name, path):
        if isinstance(value, str):
            if not re.match(r"\s*[-+]?\s*\.?\d", value):
                return value  # (a word: XY, last, a sketch's name)
            try:
                return float(read(value))
            except Exception as exc:
                raise FormError("%s: %r is not a length (%s)." % (path, value, exc)) from exc
        if isinstance(value, dict):
            return {k: item if k in _PLAIN else walk(item, k, "%s.%s" % (path, k)) for k, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [walk(item, name, path) for item in value]
        return value

    out = []
    for number, edit in enumerate(edits, 1):
        if not isinstance(edit, dict):
            out.append(edit)
            continue
        tool = ft.TOOLS.get(there.get(snake(edit.get("do", "")), ""))
        rows = dict(rows_of(tool)) if tool is not None else {}
        new = {}
        for key, item in edit.items():
            row = rows.get(snake(key))
            if key in _PLAIN or row is not None and row.unit != "mm":
                new[key] = item
            else:
                new[key] = walk(item, key, "Edit %d (%s): %s" % (number, snake(edit.get("do", "")), key))
        out.append(new)
    return out


# -------------------------------------------------------------------- one edit
def rows_of(tool):
    """[(name in an edit, the row)] of a tool's dialog."""
    return [(snake(o.name), o) for o in tool.options]


def told(tool):
    """What an edit of this tool takes, in one line."""
    boxes = ["%s%s" % (snake(n.name), "" if n.least else " (optional)") for n in tool.needs]
    rows = []
    for name, o in rows_of(tool):
        value = " | ".join(o.choices) if o.kind == "choice" else o.unit or o.kind
        rows.append("%s (%s; %s)" % (name, value, o.default))
    text = "picks: %s" % ", ".join(boxes) if boxes else ""
    return "; ".join(x for x in (text, "rows: %s" % ", ".join(rows) if rows else "") if x)


def _values(tool, edit, taken, name):
    rows, out = dict(rows_of(tool)), {}
    for key, value in edit.items():
        if key in taken:
            continue
        option = rows.get(snake(key))
        if option is None:
            raise FormError("%s has no %r. It takes %s." % (name, key, told(tool)))
        if option.kind == "choice":
            same = [c for c in option.choices if snake(c) == snake(value)]
            value = same[0] if same else value
        out[option.name] = value
    return out


def _outside(kind, value, find, name):
    if find is None:
        raise FormError("%s: there is no design here to pick %s in." % (name, kind))
    return find(kind, value)


def _boxes(cage, tool, edit, last, find, name):
    """(the picks for the tool's boxes, the words of the edit that said them)."""
    boxes, taken, places = {}, {"do", "pick"}, None
    alone = [n for n in tool.needs if len(tool.needs) == 1]
    for need in tool.needs:
        key = snake(need.name)
        words = [
            w for w in (key, snake(need.kinds[0]) if len(need.kinds) == 1 else key) if w in edit
        ]
        own = [k for k in need.kinds if k in ft.OWN_KINDS]
        given = edit[words[0]] if words else edit.get("pick") if own else None
        if words:
            taken.add(words[0])
        elif given is None and any(k in edit for k in own):  # ({"do": "crease", "edges": ...})
            given = {k: edit[k] for k in own if k in edit}
            taken.update(given)
        box = ft.empty_picks()
        if own and given is not None:
            if len(own) == 1 and not (isinstance(given, dict) or given == "last"):
                given = {own[0]: given}
            elif (
                len(own) == 1
                and isinstance(given, dict)
                and not set(given) & set((*KINDS, "bodies"))
            ):
                given = {own[0]: given}
            places = places or (Places(cage) if cage.faces else None)
            found = resolve(cage, given, last, places, words[0] if words else "pick")
            box.update({k: found[k] for k in own})
            wrong = [k for k in found if found[k] and k not in own]
            if wrong and (alone or words):
                raise FormError("%s takes %s, not %s." % (name, " or ".join(own), ", ".join(wrong)))
        elif own == ["bodies"] and len(cage.bodies()) == 1:
            box["bodies"] = cage.bodies()
        elif not own and given is not None:
            for kind in need.kinds:
                found = _outside(kind, given, find, name)
                if found:
                    box[kind] = found
                    break
            else:
                raise FormError(
                    "%s: %s names no %s here." % (name, value_words(given), " or ".join(need.kinds))
                )
        elif not own and need.kinds == ("plane",) and need.least:
            box["plane"] = _outside("plane", "XY", find or _bare, name)
        boxes[need.name] = box
    return boxes, taken


def value_words(value):
    text = repr(value)
    return text if len(text) < 80 else text[:77] + "..."


def _bare(kind, value):
    """Planes and axes given by words or numbers alone: XY, {"origin", "normal"}, Z, {"origin",
    "direction"}: lists of form_tools.Outside, or None when it is something else."""
    if kind == "plane":
        named = {
            "XY": ((1, 0, 0), (0, 1, 0)),
            "XZ": ((1, 0, 0), (0, 0, 1)),
            "YZ": ((0, 1, 0), (0, 0, 1)),
        }
        if isinstance(value, str) and value.upper() in named:
            # (positive is away from the plane as in every tool of the connector: XZ goes to +Y)
            x, y = (np.array(v, dtype=float) for v in named[value.upper()])
            z = np.abs(np.cross(x, y))
            return [
                ft.Outside(
                    "plane", frame=np.column_stack([np.zeros(3), x, y, z]), label=value, name=value
                )
            ]
        if isinstance(value, dict) and "normal" in value:
            axes = form_edit.axes_from(create._unit(value["normal"]))
            origin = np.array(value.get("origin", (0, 0, 0)), dtype=float)
            return [ft.Outside("plane", frame=np.column_stack([origin, axes.T]), name=repr(value))]
    if kind == "axis":
        way = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}.get(str(value).upper())
        origin = (0, 0, 0)
        if isinstance(value, dict) and "direction" in value:
            way, origin = create._unit(value["direction"]), value.get("origin", origin)
        if way is not None:
            axes = form_edit.axes_from(way)
            return [
                ft.Outside(
                    "axis",
                    frame=np.column_stack([np.array(origin, dtype=float), axes.T]),
                    name=repr(value),
                )
            ]
    if kind == "curves" and isinstance(value, (list, tuple)) and value:
        rows = [value] if _is_place(value[0]) else value
        if all(
            isinstance(r, (list, tuple)) and len(r) > 1 and all(map(_is_place, r)) for r in rows
        ):
            return [_curve(np.array(r, dtype=float)) for r in rows]
    return None


def _curve(points):
    """A curve given by its places: straight from one to the next, a loop when it ends where it began."""
    closed = len(points) > 3 and np.linalg.norm(points[0] - points[-1]) < 1e-6
    points = points[:-1] if closed else points
    corners = range(len(points)) if closed else range(1, len(points) - 1)
    return ft.Outside(
        "curves", points=points, corners=corners, closed=closed, name=repr(points.tolist())
    )


def _move_values(cage, edit, name, frame, places):
    """Edit Form's nine numbers from the words of an edit."""
    values = dict(form_edit.NONE)
    by = np.zeros(3)
    if "by" in edit:
        if not _is_place(edit["by"]):
            raise FormError("%s.by is [x, y, z] in mm." % name)
        by += edit["by"]
    if "to" in edit:
        if not isinstance(edit["to"], dict) or not edit["to"] or set(edit["to"]) - set("xyz"):
            raise FormError('%s.to is an object like {"z": 12}: where its middle goes.' % name)
        for k, axis in enumerate("xyz"):
            if axis in edit["to"]:
                by[k] += float(edit["to"][axis]) - frame.centre[k]
    for i in range(3):
        values["move", i] = float(by[i])
        values["turn", i] = float((edit.get("turn") or (0, 0, 0))[i])
        scale = edit.get("scale", 1.0)
        values["scale", i] = float(scale[i] if isinstance(scale, (list, tuple)) else scale)
    if not all(map(math.isfinite, values.values())):
        raise FormError("%s needs plain numbers." % name)
    return values


MOVE = {"do", "pick", "by", "out", "to", "turn", "scale", "about", "soft"}


def _move(cage, edit, last, name):
    pulled = snake(edit["do"]) == "pull_out"
    allowed = (MOVE - {"soft"}) | {"keep_creases"} if pulled else MOVE
    if set(edit) - allowed:
        raise FormError("%s takes %s." % (name, ", ".join(sorted(allowed - {"do"}))))
    if not set(edit) & {"by", "out", "to", "turn", "scale"}:
        raise FormError("%s needs by, out, to, turn or scale." % name)
    picks = resolve(cage, edit.get("pick"), last)
    if not any(picks.values()):
        raise FormError("%s needs a pick." % name)
    places = Places(cage)
    out_way = form_edit.frame(cage, picks, form_edit.SELECTION, places.points).axes[2]
    if pulled:
        cage, after = form_edit.pull_out(cage, picks, bool(edit.get("keep_creases")))
        picks = dict({k: [] for k in (*KINDS, "bodies")}, **{k: after.get(k, []) for k in KINDS})
        places = None  # (the new faces have no width yet: the surface there says nothing)
    here = cage.points if places is None else places.points
    frame = form_edit.frame(cage, picks, form_edit.WORLD, here)
    if "about" in edit:
        frame = form_edit.Frame(edit["about"])
    values = _move_values(cage, edit, name, frame, here)
    for i in range(3):
        values["move", i] += float(edit.get("out", 0.0)) * float(out_way[i])
    soft = edit.get("soft")
    soft = {"extent": "Distance", "reach": float(soft), "transition": "Smooth"} if soft else None
    mover = form_edit.Move(cage, picks, frame, form_edit.WORLD, here, soft)
    if not mover.moving:
        raise FormError("%s: what was picked is frozen." % name)
    new = symmetry.settled(cage, cage.copy(mover.points(values)))
    return new, {k: picks[k] for k in KINDS}


def _reach(cage, edit, name):
    """The surface pulled through places: the points nearest to where it is taken hold of move until
    it passes there (their partners with them)."""
    pairs = edit.get("through")
    if set(edit) - {"do", "through"} or not isinstance(pairs, (list, tuple)) or not pairs:
        raise FormError(
            "%s takes through: [[place on the form, place it shall go through], ...]." % name
        )
    places, goals = Places(cage), {}
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(map(_is_place, pair)):
            raise FormError("%s.through: each is [[x, y, z], [x, y, z]]." % name)
        i = places.nearest("points", pair[0], name)
        if i in goals:
            raise FormError("%s: two of the places take hold of the same point of the form, at %s."
                            % (name, spot(places.points[i])))  # fmt: skip
        goals[i] = np.array(pair[1], dtype=float)
    goals = _with_partners(cage, goals)
    want = places.points.copy()
    for i, goal in goals.items():
        want[i] = goal
    points = create.through(cage, want, sorted(goals)).points
    out = symmetry.settled(cage, cage.copy(points))
    off = max(float(np.linalg.norm(Places(out).points[i] - g)) for i, g in goals.items())
    if off > 1e-3 * max(places.size, 1.0):
        raise FormError("%s: the surface cannot pass through all these places at once." % name)
    return out, {"points": sorted(goals)}


BRUSH = ("kind", "path", "size", "strength", "by", "invert", "times", "refine")


def _brush(cage, edit, name):
    """A stroke of the Sculpt dialog's brushes along places on the form (one place: a dab)."""
    from . import form_brush

    kinds = " | ".join(k.lower() for k in form_brush.KINDS)
    path = edit.get("path")
    path = [path] if _is_place(path) else path
    if set(edit) - {"do", *BRUSH} or not isinstance(path, (list, tuple)) or not path or not all(map(_is_place, path)):
        raise FormError(
            "%s takes kind (%s), path ([[x, y, z], ...] on the form), size (mm across), strength (%%), by ([x, y, z], "
            "grab), invert (inflate, pinch), times, refine (true: finer faces first)." % (name, kinds))  # fmt: skip
    if "size" not in edit:
        raise FormError("%s needs size: how wide it is, mm." % name)
    by, times = edit.get("by"), edit.get("times", 1)
    if by is not None and not _is_place(by):
        raise FormError("%s.by is [x, y, z] in mm." % name)
    if isinstance(times, bool) or not isinstance(times, int) or not 1 <= times <= 50:
        raise FormError("%s.times is a whole number from 1 to 50." % name)
    return form_brush.run(cage, edit.get("kind"), path, edit["size"], edit.get("strength"), by,
                          bool(edit.get("invert")), times, bool(edit.get("refine")))  # fmt: skip


def _with_partners(cage, goals):
    out = dict(goals)
    for one in symmetry.clusters(cage):
        found = symmetry.Partners(cage, one)
        for g in range(1, len(found.moves)):
            for i, goal in goals.items():
                j = int(found.points[g][i])
                if j >= 0 and j not in out:
                    out[j] = symmetry.moved(found.moves[g], goal)
                elif j == i:  # (on the mirror: it stays on it)
                    out[i] = (out[i] + symmetry.moved(found.moves[g], goal)) / 2.0
    return out


def one(cage, edit, last=None, find=None, context=None):
    """(new cage, what is picked after, a sentence or "") of one edit."""
    if not isinstance(edit, dict) or not isinstance(edit.get("do"), str):
        raise FormError(
            'Each edit is an object with "do": the name of a tool, like {"do": "box", ...}.'
        )
    name, there = snake(edit["do"]), names()
    name = {"extrude_faces": "pull_out", "un_crease": "uncrease"}.get(name, name)
    if name in ("move", "pull_out"):
        if not cage.faces:
            raise FormError("%s: the form is empty. Make a shape first, like box." % name)
        new, after = _move(cage, dict(edit, do=name), last, name)
        return new, after, ""
    if name == "reach":
        new, after = _reach(cage, edit, name)
        return new, after, ""
    if name == "brush":
        if not cage.faces:
            raise FormError("brush: the form is empty. Make a shape first, like box.")
        new, note = _brush(cage, edit, name)
        return new, {}, note
    key = there.get(name) or next(
        (k for n, k in there.items() if n.replace("_", "") == name.replace("_", "")), None
    )
    if key is None:
        raise FormError(
            "There is no edit %r. There are: %s." % (edit["do"], ", ".join([*OWN, *there]))
        )
    tool = ft.TOOLS[key]
    if tool.needs_cage and not cage.faces:
        raise FormError("%s: the form is empty. Make a shape first, like box." % name)
    boxes, taken = _boxes(cage, tool, edit, last, _finder(find), name)
    new, after = tool(cage, boxes, _values(tool, edit, taken, name), context)
    wrong = new.problems()
    if wrong:
        raise FormError(wrong[0])
    return new, {k: after.get(k, []) for k in KINDS}, after.get("note", "")


def _finder(find):
    def both(kind, value):
        found = _bare(kind, value)
        return found if found else find(kind, value) if find is not None else None

    return both


def run(cage, edits, find=None, context=None):
    """(the cage after all edits, [a line on each]). One that cannot be done raises FormError with its
    number: nothing of the list counts then."""
    said, last = [], None
    for number, edit in enumerate(edits, 1):
        name = snake(edit.get("do", "")) if isinstance(edit, dict) else "?"
        try:
            new, last, note = one(cage, edit, last, find, context)
        except FormError as exc:
            text = str(exc)
            raise FormError("Edit %d (%s): %s" % (number, name, text)) from exc
        said.append(_line(number, name, cage, new, last, note))
        cage = new
    return cage, said


def _line(number, name, old, new, after, note):
    more = len(new.faces) - len(old.faces)
    parts = ["%+d faces" % more] if more else []
    picked = [(k, after.get(k)) for k in KINDS if after.get(k)]
    if picked and new.faces:
        kind, some = picked[0]
        places = Places(new)
        rows = [
            places.of(kind)[places.edge_names.index(i) if kind == "edges" else i]
            for i in some[:200]
        ]
        if len(rows) == 1:
            parts.append("picked now: the %s at %s" % (kind[:-1], spot(rows[0])))
        elif more or name in OWN:
            low, high = np.min(rows, axis=0), np.max(rows, axis=0)
            parts.append(
                "picked now: %d %s from %s to %s" % (len(some), kind, spot(low), spot(high))
            )
    if note:
        parts.append(note.rstrip("."))
    return "%d %s: %s." % (number, name, "; ".join(parts) or "done")


# -------------------------------------------------------------------- what is there
def facts(cage):
    """A form body in plain numbers."""
    level = 3 if len(cage.faces) < 300 else 2
    made = fs.Refined(cage, level)
    low, high = made.points.min(axis=0), made.points.max(axis=0)
    out = {
        "faces": len(cage.faces),
        "points": len(cage.points),
        "closed": cage.is_closed(),
        "from": _round(low),
        "to": _round(high),
        "size": _round(high - low),
    }
    if out["closed"]:
        # (flat pieces cut the bends short, a quarter as much on pieces half as long: without that part)
        rough = fs.Refined(cage, level - 1).volume()
        out["volume"] = round((4.0 * made.volume() - rough) / 3.0, 1)
    else:
        out["open rims"] = _rims(Places(cage))
    measured = form_analysis.look(cage)
    if measured["thinnest"]:
        far, place = measured["thinnest"]
        out["thinnest wall"] = {"mm": round(far, 3), "at": _round(place)}
    if measured["tightest"]:
        radius, place, way = measured["tightest"]
        out["tightest bend"] = {"radius": round(radius, 3), "at": _round(place), "way": way}
    if cage.creases:
        out["creases"] = len(cage.creases)
    if cage.tees:
        out["t points"] = len(cage.tees)
    if cage.symmetry:
        out["symmetry"] = [_symmetry(s) for s in cage.symmetry]
    return out


def _round(row, digits=2):
    return [round(float(x), digits) + 0.0 for x in row]


def _rims(places):
    left, out = set(places.cage.rim()), []
    while left:
        middle = places.points[list(min(left))].mean(axis=0)
        some = _rim(places, middle, "rim")
        left -= set(some)
        rows = places.points[sorted({i for e in some for i in e})]
        out.append({"edges": len(some), "middle": _round(rows.mean(axis=0)), "at": _round(rows[0])})
    return out


def _symmetry(entry):
    if entry["kind"] == "mirror":
        text = "mirror at %s, normal %s" % (spot(entry["origin"]), spot(entry["normal"]))
    else:
        text = "%d alike parts round %s, axis %s" % (
            entry["count"],
            spot(entry["origin"]),
            spot(entry["axis"]),
        )
    return text + (", some of it left out" if entry.get("isolated") else "")


def listed(cage, kind, rule=None, most=60):
    """[[number, [x, y, z], [facing x, y, z]], ...] of the faces, edges or points a rule picks."""
    places = Places(cage)
    some = resolve(cage, {kind: rule or "all"}, None, places, "list")[kind]
    out = []
    for one_ in some[:most]:
        i = places.edge_names.index(one_) if kind == "edges" else one_
        out.append([list(one_) if kind == "edges" else one_, _round(places.of(kind)[i]),
                    _round(places.ways[kind][i])])  # fmt: skip
    return out, len(some)
# no-tr: end
