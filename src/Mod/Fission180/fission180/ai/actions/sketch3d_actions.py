# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tool sketch_in_space: draw, hold, round, dimension, move and delete a sketch's 3D curves
(sketch3d.py, sketch3d_constrain.py), and their listing in get_sketch."""

from ... import sketch3d, sketch3d_constrain as constrain
from ... import sketch3d_core as core
from ... import sketch3d_solve_core as solver
from ..executor import UserError
from . import action


def _round(p):
    return [round(v, 6) + 0.0 for v in p]


def listing(sketch):
    """The 3D curves as get_sketch shows them, or None."""
    obj = sketch3d.curves_of(sketch)
    if obj is None:
        return None
    points = sketch3d.resolved_points(obj, sketch)
    ties = list(obj.PointTies)
    curves = []
    edges = {owner: "Edge%d" % n for n, (_e, owner) in enumerate(sketch3d.built(obj, sketch), 1)}
    for n, pair in enumerate(core.pairs(list(obj.Lines))):
        curves.append({"name": "l%d" % n, "type": "line", "points": ["p%d" % i for i in pair],
                       "edge": edges.get(("line", n))})
    for kind, letter, texts in (
        ("spline", "s", list(obj.Splines)),
        ("arc", "a", list(getattr(obj, sketch3d.ARCS, []) or [])),
    ):
        for n, text in enumerate(texts):
            closed = core.is_closed(text)
            curves.append(
                {
                    "name": "%s%d" % (letter, n),
                    "type": "circle" if closed and kind == "arc" else kind,
                    "closed": closed,
                    "points": ["p%d" % i for i in core.parse_spline(text)],
                    "edge": edges.get((kind, n)),
                }
            )
    held = []
    for n, c in enumerate(constrain.constraints(obj)):
        if c is None:
            continue
        row = {"index": n, "kind": c.kind, "items": [r for r in c.refs if r not in solver.FLAGS]}
        if c.is_dimension:
            row["driving"] = not c.driven
            if c.name:
                row["name"] = c.name
                row["value"] = round(getattr(obj, c.name).Value, 6)
                formula = constrain.value_text(obj, n) if c.name in dict(obj.ExpressionEngine) else ""
                if formula:
                    row["expression"] = formula
            else:
                row["shows"] = constrain.value_words(obj, c)
        held.append(row)
    out = {
        "id": obj.Name,
        "points": {
            "p%d" % i: dict({"at": _round(p)}, **({"tied": True} if i < len(ties) and ties[i] else {}))
            for i, p in enumerate(points)
        },
        "curves": curves,
        "constraints": held,
        "degrees_of_freedom": constrain.freedom(obj),
    }
    handles = [
        {"name": "h%d" % n, "spline": "s%d" % s, "point": "p%d" % core.parse_spline(obj.Splines[s])[at],
         "end": "p%d" % p}
        for n, (s, at, p) in enumerate(constrain.handles(obj))
    ]
    if handles:
        out["handles"] = handles
    return out


def _number(obj, name, letters, what):
    """The number of a thing named "p3"; UserError when there is none."""
    counts = {
        "p": len(obj.Points),
        "l": len(obj.Lines) // 2,
        "s": len(obj.Splines),
        "a": len(getattr(obj, sketch3d.ARCS, []) or []),
        "h": len(constrain.handles(obj)),
    }
    counts["c"] = counts["a"]
    text = str(name)
    if text[:1] in letters and text[1:].isdigit() and int(text[1:]) < counts[text[0]]:
        return text[0], int(text[1:])
    raise UserError(
        "sketch_in_space: there is no %s %r (get_sketch lists the 3D points and curves in curves_3d)."
        % (what, name)
    )


FIXED = ("O",) + tuple(core.AXIS_DIRECTIONS) + core.PLANES


def _ref(ctx, sketch, obj, item):
    if isinstance(item, str):
        if item in FIXED:
            return item
        letter, n = _number(obj, item, "plsahc", "3D point or curve")
        return "%s%d" % (letter, n)
    from .sketch_actions import _model_picks

    kinds = [k for k in ("face", "edge") if isinstance(item, dict) and k in item]
    if len(kinds) != 1:
        raise UserError('sketch_in_space: an item is a name ("l0") or {"face" / "edge": selector}.')
    args = {kinds[0] + "s": item[kinds[0]]}
    if item.get("of"):
        args["of"] = item["of"]
    picks, _body = _model_picks(ctx, sketch, args)
    if len(picks) != 1:
        raise UserError("sketch_in_space: the %s selector must pick one, it picks %d." % (kinds[0], len(picks)))
    return constrain.reference(obj, *picks[0])


def _ends(obj, ref):
    if ref[0] == "l":
        return ["p%d" % i for i in core.pairs(list(obj.Lines))[int(ref[1:])]]
    return ["p%d" % i for i in solver.handle_pairs(list(obj.Splines), constrain.handles(obj))[int(ref[1:])]]


def _tangent(obj, sketch, refs):
    """Tangent where the two curves share an end: their directions there."""
    points = sketch3d.resolved_points(obj, sketch)

    def ends(ref):
        if ref[0] == "l":
            ids = core.pairs(list(obj.Lines))[int(ref[1:])]
            return [(points[i], ref) for i in ids]
        texts = obj.Splines if ref[0] == "s" else getattr(obj, sketch3d.ARCS, [])
        if ref[0] not in "sa" or core.is_closed(texts[int(ref[1:])]):
            return []
        ids = core.parse_spline(texts[int(ref[1:])])
        if ref[0] == "a":
            return [(points[ids[0]], "t%ss" % ref[1:]), (points[ids[2]], "t%se" % ref[1:])]
        return [(points[ids[0]], (int(ref[1:]), 0)), (points[ids[-1]], (int(ref[1:]), len(ids) - 1))]

    for p, a in ends(refs[0]):
        for q, b in ends(refs[1]):
            if core.length(core.sub(p, q)) <= 1e-6:
                return [
                    "h%d" % constrain.add_handle(obj, *r) if isinstance(r, tuple) else r for r in (a, b)
                ]
    if "s" in (refs[0][0], refs[1][0]):
        raise UserError("sketch_in_space: a spline can be tangent where it starts or ends on the curve.")
    return refs


def _dimension(obj, sketch, refs, along):
    if len(refs) == 1:
        ref = refs[0]
        if ref[0] == "a":
            closed = core.is_closed(getattr(obj, sketch3d.ARCS)[int(ref[1:])])
            return solver.Constraint(solver.DIAMETER if closed else solver.RADIUS, [ref])
        if ref[0] not in "lh":
            raise UserError("sketch_in_space: a dimension of one thing takes a line, an arc or a handle.")
        refs = _ends(obj, ref)
    m = constrain.model(obj, sketch, sketch3d.resolved_points(obj, sketch))
    m.outside.update(constrain._outside(obj, sketch, [solver.Constraint("length", refs)]))
    points = [m.point_of(r) is not None for r in refs]
    if all(points):
        if along:
            got = refs + [along]
            return solver.Constraint(solver.DISTANCE, got + [solver.side(m, got)])
        return solver.Constraint(solver.LENGTH, refs)
    if points[1]:
        refs = refs[::-1]
    flat = refs[1] in core.PLANES or m.outside.get(refs[1], ("",))[0] in ("plane", "surface")
    if any(points):
        return solver.Constraint(solver.DISTANCE, refs + ([solver.side(m, refs)] if flat else []))
    if m.line_of(refs[0]) is None:
        refs = refs[::-1]
        flat = False
    if flat:
        return solver.Constraint(solver.ANGLE, refs + [solver.side(m, refs)])
    return solver.Constraint(solver.ANGLE, refs + solver.rays(m, refs))


def _curves(ctx, sketch, items):
    """Draw the curves; returns how many."""
    made = 0

    def place(p):
        p = tuple(float(v) for v in p)
        return p, sketch3d.ORIGIN_TIE if core.length(p) <= 1e-9 else ""

    for item in items:
        if "line" in item:
            pts = [place(p) for p in item["line"]]
            for (a, ta), (b, tb) in zip(pts, pts[1:]):
                if core.length(core.sub(a, b)) <= 1e-9:
                    raise UserError("sketch_in_space: a line needs two different points.")
                sketch3d.add_line(sketch, a, b, ta, tb)
                made += 1
            continue
        kind = [k for k in ("arc", "circle", "spline") if k in item][0]
        pts = [place(p) for p in item[kind]]
        points, ties = [p for p, _t in pts], [t for _p, t in pts]
        if kind == "spline":
            add = sketch3d.add_closed_spline if item.get("closed") else sketch3d.add_spline
            add(sketch, points, ties)
        else:
            if solver.circle(*points) is None:
                raise UserError("sketch_in_space: the three points of an %s are on one line." % kind)
            sketch3d.add_arc(sketch, *points, closed=kind == "circle", ties=ties)
        made += 1
    return made


@action("sketch_in_space")
def sketch_in_space(ctx, args):
    from ... import parameters
    from .sketch_actions import _broken, _sketch

    sketch = _sketch(ctx, args["sketch"])
    doc = sketch.Document
    said, notes = [], []

    def work():
        if args.get("curves"):
            said.append("%d curve(s) drawn" % _curves(ctx, sketch, args["curves"]))
        obj = sketch3d.curves_of(sketch)
        if obj is None:
            raise UserError("sketch_in_space: %s has no 3D curves yet: give curves." % sketch.Name)
        for item in args.get("fillets") or []:
            points = sketch3d.resolved_points(obj, sketch)
            at = tuple(float(v) for v in item["at"])
            near = min(range(len(points)), key=lambda i: core.length(core.sub(points[i], at)))
            if core.length(core.sub(points[near], at)) > 1e-4:
                raise UserError("sketch_in_space: there is no 3D corner at %s." % list(at))
            got = parameters.read(doc, _typed(item["radius"]), "length")
            constrain.fillet(obj, near, got.value, None if got.plain else got.freecad)
            said.append("corner rounded")
        for item in args.get("handles") or []:
            _p, n = _number(obj, item["point"], "p", "3D point")
            found = [
                (s, core.parse_spline(t).index(n))
                for s, t in enumerate(obj.Splines)
                if n in core.parse_spline(t)
            ]
            if not found:
                raise UserError("sketch_in_space: %s is no fit point of a spline." % item["point"])
            handle = constrain.add_handle(obj, *found[0])
            if "end" in item:
                end = constrain.handles(obj)[handle][2]
                sketch3d.move_point(obj, end, tuple(float(v) for v in item["end"]))
            said.append("handle h%d" % handle)
        for item in args.get("constraints") or []:
            refs = [_ref(ctx, sketch, obj, i) for i in item["items"]]
            kind = item["kind"]
            count = {"fix": 1, "symmetric": 3}.get(kind, 2)
            if len(refs) != count:
                raise UserError(
                    "sketch_in_space: %s takes %d thing%s." % (kind, count, "" if count == 1 else "s")
                )
            if kind == "tangent":
                refs = _tangent(obj, sketch, refs)
            elif kind == "symmetric":
                m = constrain.model(obj, sketch, sketch3d.resolved_points(obj, sketch))
                m.outside.update(constrain._outside(obj, sketch, [solver.Constraint(kind, refs)]))
                refs += [solver.CROSSED] if solver.crossed(m, refs) else []
            elif kind == "curvature":
                refs = constrain.bend_refs(obj, sketch, refs)
            elif kind == "concentric":
                refs = ["c" + r[1:] if r[0] == "a" else r for r in refs]
            elif kind == "fix":
                m = constrain.model(obj, sketch, sketch3d.resolved_points(obj, sketch))
                refs = ["p%d" % i for i in m.points_in(refs[0])] or refs
            elif kind in ("coincident", "midpoint") and refs[1][0] == "p" and refs[0][0] not in "pcO":
                refs = refs[::-1]
            elif refs[0] in FIXED:
                refs = refs[::-1]
            _number_, note = constrain.add(obj, solver.Constraint(kind, refs))
            if note:
                notes.append(note)
            said.append(kind)
        for item in args.get("dimensions") or []:
            refs = [_ref(ctx, sketch, obj, i) for i in item["items"]]
            n, note = constrain.add(obj, _dimension(obj, sketch, refs, item.get("along")))
            if note:
                notes.append(note)
                if "value" in item:
                    raise UserError("sketch_in_space: %s" % note)
            elif "value" in item:
                constrain.set_value(obj, n, _typed(item["value"]))
            said.append(constrain.describe(obj, constrain.constraints(obj)[n]))
        for name, value in (args.get("values") or {}).items():
            found = [n for n, c in enumerate(constrain.constraints(obj)) if c and c.name == name]
            if not found:
                raise UserError("sketch_in_space: there is no dimension %r (get_sketch lists them)." % name)
            constrain.set_value(obj, found[0], _typed(value))
            said.append(constrain.describe(obj, constrain.constraints(obj)[found[0]]))
        for item in args.get("move") or []:
            _p, n = _number(obj, item["point"], "p", "3D point")
            if not sketch3d.move_point(obj, n, tuple(float(v) for v in item["to"])):
                raise UserError("sketch_in_space: the constraints hold %s where it is." % item["point"])
            said.append("%s moved" % item["point"])
        _delete(obj, args.get("delete") or [], said)
        doc.recompute()

    def _typed(value):
        # (a number of the AI is mm or degrees whatever the design's units are)
        return value if isinstance(value, str) else repr(float(value)) + unit_for

    unit_for = ""
    try:
        from ... import browser_core

        if browser_core.doc_length_unit(doc) != "mm":
            unit_for = " mm"
    except Exception:
        pass
    before = _broken(doc)
    try:
        ctx.change(work)
    except ValueError as exc:
        if isinstance(exc, UserError):
            raise
        raise UserError("sketch_in_space: %s" % exc)
    now = listing(sketch)
    names = " ".join(
        "%s: %s." % (c["name"], c["edge"]) for c in (now or {}).get("curves", []) if c["edge"]
    )
    return ctx.done(
        "Done: 3D Sketch in %s: %s. %s%d way(s) left to move. %s"
        % (
            sketch.Name,
            ", ".join(said) or "nothing",
            (" ".join(notes) + " ") if notes else "",
            now["degrees_of_freedom"] if now else 0,
            ("Curves (edges of %s): %s" % (now["id"], names)) if now else "",
        ),
        doc,
        before,
    )


def _delete(obj, names, said):
    owners, handles, numbers = [], [], []
    for name in names:
        if isinstance(name, int):
            if not 0 <= name < len(constrain.texts(obj)):
                raise UserError("sketch_in_space: there is no 3D constraint %d." % name)
            numbers.append(name)
            continue
        letter, n = _number(obj, name, "lsah", "3D curve or handle")
        if letter == "h":
            handles.append(n)
        else:
            owners.append(({"l": "line", "s": "spline", "a": "arc"}[letter], n))
    if numbers:
        constrain.remove(obj, numbers)
    for n in sorted(handles, reverse=True):
        constrain.remove_handle(obj, n)
    if owners:
        sketch3d.remove_curves(obj, owners, keep_empty=True)
    if names:
        said.append("%d deleted" % len(names))
