# SPDX-License-Identifier: LGPL-2.1-or-later
"""Booleans that check what they give back (Combine, and an extrude's cut / intersect).

OpenCASCADE can answer a boolean with a result that is plainly wrong and still "valid": a
Join of six copies of a body moved +-0.2 mm that left two of them out, and a Cut of six such
copies, whose faces lay exactly on faces earlier copies had cut, that made the body bigger
(15,536 -> 16,702 mm3) and broke it into 128 solids (AI report, 2026-12-20, issues 10 and 11).
Fission 180 reported both as done.

run() does the boolean and checks the answer against what any correct one must be:

- a cut never adds material, and takes away no more than its tools hold;
- a join is never smaller than its biggest input, never bigger than all of them together,
  never in more pieces than its inputs, and keeps every input (an input that reaches past the
  result's box is checked for real: what of it lies outside the result);
- an intersect is never bigger than its smallest input;
- a few points just inside each body (PROBES: the middle of some of its faces, moved a
  little inwards, confirmed inside it and not near a surface) say what the answer must hold:
  after a join every point of every body is in it and each of its own points is in some
  body; after a cut a point of a tool that lies in the target is gone, a point of the target
  outside every tool stays, and each of its own points lies in the target and in no tool;
  after an intersect each of its own points lies in every body, and a point of the target
  inside every tool is in it. This finds a body left out, or a tool not taken away, inside
  the others' box, where volumes and boxes alone do not tell;
- a cut that falls into many more pieces than it had is suspect (it is tried again; when no
  way gives an answer without that, the pieces are real: the answer in the fewest is kept).

The volumes are FreeCAD's own at first. When they say that something is wrong they are read once more,
exactly (mass_exact): on a finished form's large smooth faces FreeCAD's are up to 0.3 % off, and a right
join of a computer mouse and a box was refused for being "bigger than both together" (2026-12-23).

A wrong answer is tried again: with a fuzzy value (OpenCASCADE then treats faces closer than
it as one: near-coincident faces), then one tool at a time, then both. Where free-form faces take part
(a finished form) the answer has to be a sound solid too: the flat side of a box that lies along the seams of a
form, in its middle plane, left the form whole or gave a broken solid (2026-12-23). There a fuzzy value cuts
along the seams themselves; where the flat side only just touches the form, the tools are at last moved a hair
aside (HAIRS). The first answer that
passes is used (said in the log); when none does, BooleanRefused says why in plain words
instead of a wrong body being reported as done.

In pieces (piecewise.py): run.pieces(...) stops between two of these calls of OpenCASCADE, for a dialog that has the
window to keep alive. Nothing is kept outside of it, so it may be dropped half way or run beside another one.

No Qt; logs are prefixed "[Fission 180]".
"""

import FreeCAD as App

from . import inside_solid, shape_checks, shape_read
from .piecewise import in_pieces
from .i18n import tjoin, tr, trn

OPERATIONS = ("join", "cut", "intersect")
FINE = 1e-6  # mm: faces a rounding apart (a boss's wall 4e-6 off the round end under it, which
# FUZZY's values lost whole)
FUZZY = (1e-5, 1e-4)  # mm: near-coincident faces (a move's rounding) are taken as one
REL = 1e-4  # volumes agree when within this share of the biggest one (OpenCASCADE's
# volume of a curved body is an integration: never trusted to the last digits)
PIECES = 4  # a cut into more than this many times its inputs' pieces is suspect...
MIN_PIECES = 8  # ...and into more than this many

COARSE = 1e-3  # mm: the last fuzzy value, for free-form bodies
HAIRS = (1e-4, 8e-4)  # mm: a tool is moved so little aside (free-form bodies)
ASIDE = (0.77, 0.53, 0.35)  # ... this way: along no axis, so every flat side moves

PROBES = 6  # points per body: a fixed number, so a body of 2000 faces costs no more
NEAR = 2e-4  # mm: a point closer than this to a surface is not used (twice the biggest fuzzy)
ON = 1e-6  # mm: the tolerance a point of the answer is classified with
BUDGET = 8000  # faces classified against, at most, per answer judged (4 points on 2000 faces)

_COUNTS = {"retried": 0, "refused": 0}  # (tests read them)


class BooleanRefused(ValueError):
    """No way of doing the boolean gave a correct answer; the message says what was wrong."""


def _log(text):
    try:
        App.Console.PrintLog("[Fission 180] boolean: %s\n" % text)
    except Exception:
        pass


def _solids(shape):
    try:
        return list(shape.Solids)
    except Exception:
        return []


def _volumes(shape):
    """The signed volume of each of the shape's solids (an inside-out solid's is negative)."""
    from . import mass_exact

    found = []
    for solid in _solids(shape):
        try:
            found.append(mass_exact.signed(solid))
        except Exception:
            found.append(0.0)
    return found


def _volume(shape, volumes=None):
    """The volume of the shape's solids (each counted on its own, unsigned)."""
    return sum(abs(v) for v in (_volumes(shape) if volumes is None else volumes))


@in_pieces
def _exact_volume(shape):
    """_volume, but right to the last digits for free-form faces too."""
    from . import mass_exact

    total = 0.0
    for solid in _solids(shape):
        plain = mass_exact.signed(solid)  # (an inside-out solid is not measured there: its own number)
        total += mass_exact.volume(solid) if plain > 0 else abs(plain)
        yield
    return total


class _Facts:
    """What the inputs hold, measured once."""

    def __init__(self, base, tools, signs=None):
        """`signs`: _volumes() of the target and of each tool, when they are known."""
        self.base = base
        self.tools = list(tools)
        self.signs = signs or [_volumes(shape) for shape in [base] + self.tools]
        self.vb = _volume(base, self.signs[0])
        self.vt = [_volume(t, v) for t, v in zip(self.tools, self.signs[1:])]
        self.pieces = len(_solids(base)) + sum(max(1, len(_solids(t))) for t in self.tools)
        self.eps = max(1e-6, REL * max([self.vb] + self.vt + [sum(self.vt)]))
        self._points = self._exact = self._formed = self._free = None

    def formed(self):
        """A free-form body takes part."""
        if self._formed is None:
            from . import mass_exact

            try:
                self._formed = any(map(mass_exact.free_form, [self.base] + self.tools))
            except Exception:
                self._formed = False
        return self._formed

    @in_pieces
    def free(self):
        """A free-form body takes part, and all of them are sound: so the answer has to be sound too. (Whether big
        bodies are sound takes long: asked only once there is an answer that is not, or none.)"""
        if self._free is None:
            try:
                free = self.formed()
                for shape in [self.base] + self.tools:
                    free = free and shape_checks.is_valid(shape)
                    yield
            except Exception:
                free = False
            self._free = free
        return self._free

    @in_pieces
    def exact(self):
        """(target's volume, [the tools'], how far apart volumes may be), read exactly, once."""
        if self._exact is None:
            vb, vt = (yield from _exact_volume.pieces(self.base)), []
            for tool in self.tools:
                vt.append((yield from _exact_volume.pieces(tool)))
            self._exact = vb, vt, max(1e-6, REL * max([vb] + vt + [sum(vt)]))
        return self._exact

    @in_pieces
    def points(self):
        """[probes of the target, probes of each tool] (worked out once for every way)."""
        if self._points is None:
            points = []
            for shape, volumes in zip([self.base] + self.tools, self.signs):
                points.append((yield from probes.pieces(shape, volumes=volumes)))
            self._points = points
        return self._points


@in_pieces
def _measured(base, tools):
    """_Facts(base, tools)"""
    signs = []
    for shape in [base] + list(tools):
        signs.append(_volumes(shape))
        yield
    return _Facts(base, tools, signs)


def _clear_path(face, faces, boxes, start, end):
    """True when no face of `faces` but `face` comes within NEAR of the segment start-end."""
    import Part

    box = App.BoundBox(start, end)
    box.enlarge(NEAR)
    segment = None
    for other, other_box in zip(faces, boxes):
        if not other_box.intersect(box) or other.isSame(face):
            continue
        if segment is None:
            segment = Part.LineSegment(start, end).toShape()
        try:
            if other.distToShape(segment)[0] < NEAR:
                return False
        except Exception:
            return False
    return True


def _under(solid, face, depths, faces, boxes, outward):
    """A point just under the middle of `face`, inside `solid` and at least NEAR from every
    surface; None when there is none (a face with a hole in its middle, a wall thinner than
    the depths). Found without classifying against the whole solid (44 ms a point on a body
    of 2000 faces): going inwards from the middle of a face, the point stays inside as long
    as the way there comes near no other face."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        on = face.valueAt(u, v)
        if not face.isInside(on, 1e-7, True):
            return None
        normal = face.normalAt(u, v)  # (outward for a solid's face, its orientation counted)
        if normal.Length < 1e-12:
            return None
        normal.normalize()
    except Exception:
        return None
    for depth in depths:
        point = on - normal * (outward * depth)
        try:
            if _clear_path(face, faces, boxes, on, point):
                return point
        except Exception:
            return None
    return None


@in_pieces
def probes(shape, count=PROBES, volumes=None):
    """Up to `count` points inside `shape`'s solids, each just under the middle of one of its
    faces (faces taken evenly over the shape: the same few on a big body)."""
    points = []
    solids = _solids(shape)
    if not solids:
        return points
    try:
        diag = shape.BoundBox.DiagonalLength
    except Exception:
        return points
    depths = []
    for depth in (1e-3 * diag, 1e-4 * diag, 1e-3):
        depth = max(depth, 5 * NEAR)
        if depth not in depths:
            depths.append(depth)
    per = max(1, -(-count // len(solids)))
    if volumes is None or len(volumes) != len(solids):
        volumes = _volumes(shape)
    for solid, volume in zip(solids, volumes):
        try:
            outward = 1.0 if volume >= 0 else -1.0  # (an inside-out solid: reversed)
            faces = list(solid.Faces)
            boxes = list(map(shape_read.of("BoundBox"), faces))
        except Exception:
            continue
        stride = max(1, len(faces) // (2 * per))  # at most twice `per` faces looked at
        found = 0
        for face in faces[::stride]:
            if found >= per or len(points) >= count:
                break
            point = _under(solid, face, depths, faces, boxes, outward)
            yield
            if point is not None:
                points.append(point)
                found += 1
    return points


class _Budget:
    """How much classifying a judge may do: a point classified against a solid costs its
    number of faces (44 ms for 2000 faces). Spent, the remaining points are not looked at.
    Each shape's solids, their boxes and face counts are read once."""

    def __init__(self, faces=BUDGET):
        self.left = faces
        self._known = {}

    def solids(self, shape):
        """[(inside_solid.Inside of a solid, its box, its number of faces)] of `shape`."""
        key = id(shape)
        found = self._known.get(key)
        if found is None:
            found = []
            for solid in _solids(shape):
                try:
                    found.append((inside_solid.Inside(solid), solid.BoundBox, solid.countElement("Face")))
                except Exception:
                    continue
            self._known[key] = (shape, found)  # (the shape kept: its id stays its own)
            return found
        return found[1]

    def take(self, cost):
        if cost > self.left:
            return False
        self.left -= cost
        return True


def _holds(shape, point, budget, tol=ON):
    """True when `point` lies in one of `shape`'s solids (on its surface counts, within
    `tol`); None when the budget is spent before that is known."""
    for solid, box, cost in budget.solids(shape):
        try:
            if not (
                box.XMin - tol <= point.x <= box.XMax + tol
                and box.YMin - tol <= point.y <= box.YMax + tol
                and box.ZMin - tol <= point.z <= box.ZMax + tol
            ):
                continue
            if not budget.take(cost):
                return None
            if solid.holds(point, tol, True):
                return True
        except Exception:
            continue
    return False


def _deep_in(shape, point, budget):
    """True when `point` lies in `shape` at least NEAR from its surface (None: not known)."""
    for solid, box, cost in budget.solids(shape):
        try:
            if not box.isInside(point):
                continue
            if not budget.take(cost):
                return None
            if solid.holds(point, NEAR, False):
                return True
        except Exception:
            continue
    return False


def _what(i):
    return tr("the target body") if i == 0 else tr("tool body {number}", number=i)


def _rounds(points):
    """(body index, point) taking one point of each body in turn: when the budget runs out,
    every body has had its first points looked at."""
    out = []
    for k in range(max([len(p) for p in points] + [0])):
        for i, pts in enumerate(points):
            if k < len(pts):
                out.append((i, pts[k]))
    return out


@in_pieces
def _by_points(result, facts, operation, budget=None, volumes=None):
    """What the probes say is wrong with `result` ([] when nothing). A check whose answer
    the budget does not reach is left out (taken as fine)."""
    budget = budget or _Budget()
    points = yield from _Facts.points.pieces(facts)
    inputs = [facts.base] + facts.tools
    own = yield from probes.pieces(result, max(2, PROBES // 2), volumes)
    wrong = []
    if operation == "join":
        lost = set()
        for i, p in _rounds(points):
            if i not in lost and _holds(result, p, budget) is False:
                lost.add(i)
            yield
        if lost:
            wrong.append(tr("the join left out part of {bodies}", bodies=tjoin(", ", (_what(i) for i in sorted(lost)))))
        for p in own:
            found = [_holds(b, p, budget, NEAR) for b in inputs]
            if None not in found and not any(found):
                wrong.append(tr("the join holds material none of its bodies had"))
                break
            yield
    elif operation == "cut":
        kept = set()
        for i, p in _rounds(points[1:]):  # a tool's points in the target: gone
            if i + 1 in kept:
                continue
            if _deep_in(facts.base, p, budget) and _holds(result, p, budget):
                kept.add(i + 1)
            yield
        if kept:
            wrong.append(
                tr(
                    "the cut left in place what {bodies} should take away",
                    bodies=tjoin(", ", (_what(i) for i in sorted(kept))),
                )
            )
        for p in points[0]:  # the target's points outside every tool: kept; those in a tool: gone
            clear = [_holds(t, p, budget, NEAR) for t in facts.tools]
            yield
            if None in clear:
                continue
            if any(clear):
                deep = [i for i, t in enumerate(facts.tools) if clear[i] and _deep_in(t, p, budget)]
                if deep and not kept and _holds(result, p, budget):
                    wrong.append(
                        tr("the cut left in place what {bodies} should take away", bodies=_what(deep[0] + 1))
                    )
                    break
                continue
            if _holds(result, p, budget) is False:
                wrong.append(tr("the cut took away material no tool body covers"))
                break
        for p in own:
            if _holds(facts.base, p, budget, NEAR) is False:
                wrong.append(tr("the cut holds material outside the target body"))
                break
            yield
    else:
        for p in own:
            found = [_holds(b, p, budget, NEAR) for b in inputs]
            if False in found:
                wrong.append(tr("the intersection holds material outside one of its bodies"))
                break
            yield
        # (an empty shell "holds" every point: with no volume nothing is held)
        # (compared with the smallest body: next to a box of 200 mm a chip of 400 mm3 was "nothing")
        empty = abs(_volume(result, volumes)) <= 1e-6 * min([facts.vb] + facts.vt)
        for p in points[0]:
            inside = [_deep_in(t, p, budget) for t in facts.tools]
            yield
            if None in inside or not all(inside):
                continue
            if empty or _holds(result, p, budget) is False:
                wrong.append(tr("the intersection left out material every body shares"))
                break
    return wrong


def _aside(tools, hair):
    """The tools, moved a hair."""
    out = []
    for tool in tools:
        tool = tool.copy()
        tool.translate(App.Vector(*ASIDE) * hair)
        out.append(tool)
    return out


@in_pieces
def _do(base, tools, operation, fuzzy=0.0, one_by_one=False):
    """One way of doing the boolean -> its shape (raises what OpenCASCADE raises)."""
    if operation == "intersect":
        result = base
        for tool in tools:  # the volume the base shares with every tool
            if result is not base:
                yield
            result = result.common(tool, fuzzy) if fuzzy else result.common(tool)
        return result
    method = "fuse" if operation == "join" else "cut"
    if one_by_one or len(tools) == 1:
        result = base
        for tool in tools:
            if result is not base:
                yield
            call = getattr(result, method)
            result = call(tool, fuzzy) if fuzzy else call(tool)
        return result
    call = getattr(base, method)
    return call(tools, fuzzy) if fuzzy else call(tools)


def _short_of(result, shape, tol):
    """True when `shape`'s box reaches past `result`'s by more than tol on some side."""
    try:
        a, b = result.BoundBox, shape.BoundBox
    except Exception:
        return False
    return (
        b.XMin < a.XMin - tol
        or b.YMin < a.YMin - tol
        or b.ZMin < a.ZMin - tol
        or b.XMax > a.XMax + tol
        or b.YMax > a.YMax + tol
        or b.ZMax > a.ZMax + tol
    )


def _lost(result, shape):
    """The volume of `shape` that lies outside `result` (0 when it is all inside)."""
    try:
        return _volume(shape.cut(result))
    except Exception:
        return 0.0  # cannot tell: not taken as lost


def _by_volume(v, vb, vt, eps, operation):
    """What the volume of an answer (v) says is wrong with it: vb the target's, vt the tools'."""
    wrong = []
    if operation == "cut":
        if v > vb + max(1e-6, REL * vb):  # (a big tool says nothing about how exact a small body is)
            wrong.append(
                tr(
                    "the cut added material ({before} mm3 before, {after} mm3 after)",
                    before="%.1f" % vb,
                    after="%.1f" % v,
                )
            )
        if v < vb - sum(vt) - eps:
            wrong.append(
                tr(
                    "the cut took away more than the tool bodies hold ({before} mm3 before, {after} mm3 "
                    "after, the tools {tools} mm3)",
                    before="%.1f" % vb,
                    after="%.1f" % v,
                    tools="%.1f" % sum(vt),
                )
            )
    elif operation == "join":
        biggest = max([vb] + vt)
        if v < biggest - eps:
            wrong.append(
                tr(
                    "the join came out smaller ({volume} mm3) than its biggest body ({biggest} mm3)",
                    volume="%.1f" % v,
                    biggest="%.1f" % biggest,
                )
            )
        if v > vb + sum(vt) + eps:
            wrong.append(
                tr(
                    "the join came out bigger ({volume} mm3) than all its bodies together ({together} mm3)",
                    volume="%.1f" % v,
                    together="%.1f" % (vb + sum(vt)),
                )
            )
    else:
        smallest = min([vb] + vt)
        if v > smallest + max(1e-6, REL * smallest):
            wrong.append(
                tr(
                    "the intersection came out bigger ({volume} mm3) than its smallest body ({smallest} mm3)",
                    volume="%.1f" % v,
                    smallest="%.1f" % smallest,
                )
            )
    return wrong


@in_pieces
def judge(result, facts, operation, pieces=True, budget=None):
    """(hard, soft) lists of what is wrong with `result`; hard: no correct boolean gives
    that; soft: suspect (tried again; kept when every way agrees)."""
    hard, soft = [], []
    if result is None:
        return [tr("it gave no shape")], soft
    volumes = _volumes(result)
    yield
    n = len(volumes)
    eps = facts.eps
    hard = _by_volume(_volume(result, volumes), facts.vb, facts.vt, eps, operation)
    if hard:  # (is it the shape, or how it was measured?)
        try:
            exact = yield from _exact_volume.pieces(result)
            hard = _by_volume(exact, *(yield from _Facts.exact.pieces(facts)), operation)
        except Exception as exc:
            _log("not measured exactly: %s" % exc)
    if operation == "cut":
        limit = max(MIN_PIECES, PIECES * facts.pieces)
        if pieces and n > limit:
            soft.append(tr("the result fell into {count} separate solids", count=n))
    elif operation == "join":
        if n > facts.pieces:
            hard.append(trn(
                "the join came out in {n} solid, more than its bodies had",
                "the join came out in {n} solids, more than its bodies had",
                n,
            ))
        if not hard:
            try:
                tol = max(1e-4, 1e-6 * result.BoundBox.DiagonalLength)
            except Exception:
                tol = 1e-4
            shapes = [(_what(0), facts.base, facts.vb)]
            shapes += [
                (_what(i + 1), t, vt)
                for i, (t, vt) in enumerate(zip(facts.tools, facts.vt))
            ]
            lost = []
            for what, shape, volume in shapes:
                if not _short_of(result, shape, tol):
                    continue
                outside = _lost(result, shape)
                yield
                if outside > max(eps, REL * volume):
                    lost.append(tr("{body} ({volume} mm3 of it)", body=what, volume="%.2f" % outside))
            if lost:
                hard.append(tr("the join left out part of {bodies}", bodies=tjoin(", ", lost)))
    if not hard and n and facts.formed():
        sound = shape_checks.is_valid(result)
        yield
        if not sound and (yield from _Facts.free.pieces(facts)):
            hard.append(tr("the result is not a sound solid"))
    if not hard:
        hard.extend((yield from _by_points.pieces(result, facts, operation, _Budget(budget or BUDGET), volumes)))
    return hard, soft


def _ways(operation, count):
    """(how, fuzzy value, one tool at a time) in the order they are tried. (how: for the log.)"""
    # no-tr: begin
    ways = [("at once", 0.0, False), ("with a fuzzy value of %g mm" % FUZZY[0], FUZZY[0], False)]
    if count == 1:
        ways.insert(1, ("with a fuzzy value of %g mm" % FINE, FINE, False))
    if count > 1 and operation != "intersect":
        ways.append(("one tool at a time", 0.0, True))
        ways.append(("one tool at a time with a fuzzy value of %g mm" % FUZZY[1], FUZZY[1], True))
    else:
        ways.append(("with a fuzzy value of %g mm" % FUZZY[1], FUZZY[1], False))
    # no-tr: end
    return ways


def _all_ways(facts, operation):  # (its pieces are None)
    """_ways with the tools each takes, and the ones for free-form bodies when it comes to them."""
    tools = facts.tools
    for way in _ways(operation, len(tools)):
        yield (*way, tools)
    for _piece in _Facts.free.pieces(facts):
        yield None
    if facts.free():
        yield "with a fuzzy value of %g mm" % COARSE, COARSE, False, tools  # no-tr
        for hair in HAIRS:
            yield "with a hair between (%g mm)" % hair, 0.0, False, _aside(tools, hair)  # no-tr


@in_pieces
def run(base, tools, operation, what="", check=True, pieces=True, budget=BUDGET):
    """`base` combined with `tools` (operation join | cut | intersect) -> the result shape,
    checked (module doc). Raises BooleanRefused when no way gives a correct answer, or the
    error of the first way when every way raised. pieces=False: a cut into many pieces is
    not suspect (an extrude's one tool). budget: how many faces its points are classified
    against (BUDGET; an extrude, recomputed often, gives half)."""
    if operation not in OPERATIONS:
        raise ValueError("Unknown operation %r." % (operation,))  # no-tr
    tools = list(tools)
    if not check:
        return (yield from _do.pieces(base, tools, operation))
    facts = yield from _measured.pieces(base, tools)
    first = None
    first_error = None
    first_problems = None
    seen = []
    for way in _all_ways(facts, operation):
        if way is None:
            yield
            continue
        how, fuzzy, one_by_one, some = way
        try:
            result = yield from _do.pieces(base, some, operation, fuzzy, one_by_one)
        except Exception as exc:
            if first_error is None:
                first_error = exc
            seen.append((how, None, ["it failed: %s" % exc], []))  # no-tr
            yield
            continue
        yield
        hard, soft = yield from judge.pieces(result, facts, operation, pieces, budget)
        if not hard and not soft:
            if seen:
                _COUNTS["retried"] += 1
                _log(
                    "%s%s: done %s; before: %s"
                    % (operation, _of(what), how, "; ".join(_said(s) for s in seen))
                )
            return result
        seen.append((how, result, hard, soft))
        if first is None:
            first, first_problems = result, (hard, soft)
    if operation == "intersect" and len(tools) == 1:
        # two bodies almost in one place: once more with one moved a hair (as Interference does)
        from . import analysis

        try:
            result = analysis._common(base, tools[0])
            yield
            if not (yield from judge.pieces(result, facts, operation, pieces, budget))[0]:
                _COUNTS["retried"] += 1
                _log("%s%s: done with a body moved a hair aside" % (operation, _of(what)))
                return result
        except Exception:
            pass
    # Every way found something. Only suspect (many pieces) and no way wrong: the pieces are
    # real; the answer in the fewest pieces is kept.
    kept = [s for s in seen if s[1] is not None and not s[2]]
    if kept:
        best = min(kept, key=lambda s: len(_solids(s[1])))
        _log("%s%s: %s (%s): kept" % (operation, _of(what), best[3][0], best[0]))
        return best[1]
    if first is None and first_error is not None:
        raise first_error
    _COUNTS["refused"] += 1
    problems = first_problems[0] or first_problems[1]
    _log("%s%s refused: %s" % (operation, _of(what), "; ".join(_said(s) for s in seen)))
    raise BooleanRefused(
        tr(
            "OpenCASCADE gave a wrong result, so nothing was changed: {problem} (tried again with a fuzzy "
            "value and one tool at a time; every way went wrong). Bodies whose faces lie almost "
            "exactly on each other cause this: move a tool body a little (0.01 mm), or join the "
            "tool bodies first and use the one body.",
            problem=problems[0],
        )
    )


def _of(what):
    return " (%s)" % what if what else ""


def _said(seen):
    how, _result, hard, soft = seen
    return "%s: %s" % (how, ", ".join(hard + soft) or "fine")
