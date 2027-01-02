# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is on a view goes on on its broken view (drawings bug hunt 2026-12-21).

Break View makes a second view that stands in for the first one, which is hidden, and TechDraw
hides a hidden view's dimensions and balloons with it: breaking a view that had its dimensions
took all of them off the sheet. Fusion keeps them. Here each of them is carried over to the
broken view: a dimension onto the same edges and corners there (it still says the whole
length), a balloon's arrow, a centre mark, and the arrows of Fission 180's own annotations. The
first view stays what they are followed on (drawing_track), so a change of the design moves
them, and they go back to it when the break is deleted or undone.

The broken view shows the view's points in two pieces, each moved along the break's axis;
Shift says where a point went."""

import json

from . import log, warn
from . import drawing_track as track
from . import drawing_core as sheet_core
from . import drawing_track_core as core

BALLOON = "Fission180CarriedFrom"  # (on a balloon: its view and arrow before the break)


def stand_in(view):
    """The broken view that is shown for `view`, or None."""
    from . import drawing

    for user in getattr(view, "InList", None) or []:
        if user.TypeId == drawing.BROKEN and drawing.same(
            drawing._get(user, "Fission180BrokenOf", None), view
        ):
            if drawing.page_of(user) is not None:
                return user
    return None


def _drawn_on(view, name):
    """True for a line drawn on the view (a centre mark's, a centreline), not of the part."""
    for getter in (view.getCosmeticEdgeBySelection, view.getCenterLineBySelection):
        try:
            if getter(name) is not None:
                return True
        except Exception:  # (what TechDraw answers for an edge of the part)
            continue
    return False


def span_of(view, axis):
    """The first and last place of the part's own lines along the axis (not a centre
    mark's: it reaches past its hole)."""
    found = []
    for name, info in drawing_elements(view):
        if not name.startswith("Edge") or _drawn_on(view, name):
            continue
        for key in ("p1", "p2"):
            if key in info:
                found.append(info[key][axis])
        if "radius" in info:
            reach = [info["center"][axis] + s * info["radius"] for s in (-1, 1)]
            found += reach if info["kind"] == "circle" else []
    if not found:
        raise ValueError("the view has no lines yet")  # no-tr
    return min(found), max(found)


class Shift:
    """Where the points of `view` are on its broken view (both at 1:1)."""

    def __init__(self, view, broken):
        from . import drawing

        self.axis = 0 if drawing._get(broken, "Fission180BreakAxis", "") == "horizontal" else 1
        marker = broken.Breaks[0]
        centre = track._centre(view)
        ends = [
            track._xy(view, centre, edge.Vertexes[0].Point)[self.axis]
            for edge in track._global_shape(marker).Edges
        ]
        self.lo, self.hi = min(ends), max(ends)
        a, b = span_of(view, self.axis), span_of(broken, self.axis)
        self.first, self.last = b[0] - a[0], b[1] - a[1]

    def point(self, p):
        """Where `p` is now, or None when the break took it out."""
        c = p[self.axis]
        if c <= self.lo + core.TOL:
            return self._moved(p, c + self.first)
        if c >= self.hi - core.TOL:
            return self._moved(p, c + self.last)
        return None

    def near(self, p):
        """point(), and for what the break took out the place in its gap (a text's)."""
        c = p[self.axis]
        if self.lo < c < self.hi:
            t = (c - self.lo) / (self.hi - self.lo)
            return self._moved(p, c + self.first + t * (self.last - self.first))
        return self.point(p)

    def _moved(self, p, value):
        out = [p[0], p[1]]
        out[self.axis] = value
        return tuple(out)


_KNOWN = {"page": None}  # (shift_of's answers while one sheet's dimensions are looked at)


def shift_of(view):
    """(the broken view shown for `view`, its Shift), or (None, None)."""
    from . import drawing

    broken = stand_in(view) if view is not None else None
    if broken is None:
        return None, None
    key = (view.Document.Name, view.Name, broken.Name)
    if _KNOWN["page"] is not None and key in _KNOWN["page"]:
        return _KNOWN["page"][key]
    found = (None, None)
    if drawing.has_geometry(view) and drawing.has_geometry(broken):
        try:
            found = (broken, Shift(view, broken))
        except Exception as exc:
            log("broken view %s: %s" % (broken.Label, exc))
    if _KNOWN["page"] is not None:
        _KNOWN["page"][key] = found
    return found


def shown_at(view, local):
    """(the view a person sees, the point there) for a point of `view`."""
    broken, shift = shift_of(view)
    return (view, local) if broken is None else (broken, shift.near(local))


def _on_paper(view, shift, x, y):
    """shift.near() for a place counted along the paper (a text's), on a turned view too."""
    from . import drawing

    turn = drawing.rotation_of(view)
    return sheet_core.turned(shift.near(sheet_core.turned((x, y), -turn)), turn)


# ------------------------------------------------------------------ dimensions
def _on_broken(infos, shift, elems, dim_type):
    """The names on the broken view of what a dimension measures (`infos`: the elements of
    the view it was made on), or None when the break took one of them out."""
    names = []
    for info in infos:
        kind = info["kind"]
        if kind == "line":
            a, b = shift.point(info["p1"]), shift.point(info["p2"])
            whole = core.find(elems, {"kind": "line", "p1": a, "p2": b}) if a and b else []
            if whole:
                names.append(whole[0])
                continue
            if len(infos) == 1 and core.corners_do(dim_type, [kind]):
                ends = [core.find(elems, {"kind": "vertex", "point": p}) if p else [] for p in (a, b)]
                return [ends[0][0], ends[1][0]] if all(ends) else None
            piece = _piece(info, [p for p in (a, b) if p], elems)
            if piece is None:
                return None
            names.append(piece)
            continue
        if kind == "vertex":
            want = {"kind": "vertex", "point": shift.point(info["point"])}
            centre = want["point"]
        else:
            centre = shift.point(info["center"])
            want = {"kind": kind, "center": centre, "radius": info.get("radius")}
        found = core.find(elems, want) if centre else []
        if not found:
            return None
        names.append(found[0])
    return names


def _piece(info, ends, elems):
    """One of the two pieces a line was broken into: it starts at an end of the line."""
    dx, dy = info["p2"][0] - info["p1"][0], info["p2"][1] - info["p1"][1]
    for name, other in elems:
        if other["kind"] != "line":
            continue
        ex, ey = other["p2"][0] - other["p1"][0], other["p2"][1] - other["p1"][1]
        if abs(dx * ey - dy * ex) > core.TOL * max(1.0, abs(dx) + abs(dy)):
            continue
        for p in ends:
            if core._close(other["p1"], p) or core._close(other["p2"], p):
                return name
    return None


def follow_dimension(dim):
    """A dimension of a view that has a broken view shown for it: onto that, and up to date
    there; back onto its view when the break is gone. None when it is none of these (then
    drawing_track goes on), else True / False (something changed)."""
    from . import drawing

    doc = dim.Document
    kept = track.aside(dim)
    if kept.get("broken") and drawing.alive(doc.getObject(kept["broken"])):
        flat = [(doc.getObject(v), n) for v, n in kept["refs"]]
        stored = kept["sources"]
    elif kept.get("broken"):
        return give_back(dim)
    else:
        if kept.get("hidden"):
            return None
        flat = track._flat(dim.References2D)
        stored = list(getattr(dim, track.PROP, []) or [])
    if not flat or any(v is None for v, _n in flat):
        return None
    view = flat[0][0]
    broken, shift = shift_of(view)
    if broken is None:
        return False if kept.get("broken") else None
    if len(stored) != len(flat):
        stored = [""] * len(flat)
    found = track._follow_all(flat, stored, {})
    names, gone = None, None in found
    if not gone:
        flat = [(v, name) for (v, _n), (name, _t) in zip(flat, found)]
        stored = [text for _n, text in found]
        infos = [track._seen(v, n) for v, n in flat]
        if None not in infos:
            names = _on_broken(infos, shift, drawing_elements(broken), dim.Type)
    data = {
        "refs": [[v.Name, n] for v, n in flat],
        "sources": stored,
        "broken": broken.Name,
        "hidden": names is None,
        "at": kept.get("at"),  # where its text was on the view, and was put on the broken one
        "put": kept.get("put"),
    }
    s = drawing.scale_of(view) or 1.0
    if not kept.get("broken"):
        data["at"] = [drawing._value(dim.X), drawing._value(dim.Y)]
        data["put"] = [c * s for c in _on_paper(view, shift, data["at"][0] / s, data["at"][1] / s)]
        dim.X, dim.Y = data["put"]
    if data == kept and [(broken.Name, n) for n in names or []] == [
        (v.Name, n) for v, n in track._flat(dim.References2D)
    ]:
        return False
    drawing._add(dim, "App::PropertyString", track.ASIDE, json.dumps(data, sort_keys=True))
    dim.setEditorMode(track.ASIDE, 2)
    drawing._add(dim, "App::PropertyLink", "Fission180View", view)
    dim.References2D = [(broken, n) for n in names or []]
    drawing._set_shown(dim, names is not None)
    dim.recompute()
    if gone and not kept.get("hidden"):
        track.note_hidden(dim)
    return True


def at_new_scale(dim, half, ratio):
    """A carried dimension's kept places when its broken view takes another scale (`half`: of
    the broken view; the text itself is moved by drawing._keep_apart)."""
    from . import drawing

    kept = track.aside(dim)
    if not (kept.get("broken") and kept.get("at") and kept.get("put")):
        return
    view = dim.Document.getObject(kept["refs"][0][0])
    if view is None:
        return
    whole = [v * drawing.scale_of(view) for v in drawing._part_half(view)]
    kept["put"] = list(sheet_core.at_new_scale(kept["put"], half, ratio))
    kept["at"] = list(sheet_core.at_new_scale(kept["at"], whole, ratio))
    setattr(dim, track.ASIDE, json.dumps(kept, sort_keys=True))


def drawing_elements(view):
    return track._all_elements(view)


def give_back(dim):
    """A carried dimension onto its own view again (its broken view goes, or is gone)."""
    from . import drawing

    kept = track.aside(dim)
    if not kept.get("broken"):
        return False
    refs = [(dim.Document.getObject(v), n) for v, n in kept["refs"]]
    if any(v is None for v, _n in refs):
        return False
    if kept.get("at") and kept.get("put"):  # (as far from there as it was dragged since)
        dim.X = kept["at"][0] + drawing._value(dim.X) - kept["put"][0]
        dim.Y = kept["at"][1] + drawing._value(dim.Y) - kept["put"][1]
    setattr(dim, track.ASIDE, "")
    track._save_sources(dim, kept["sources"])
    dim.References2D = refs
    drawing._set_shown(dim, True)
    dim.recompute()
    return True


# ------------------------------------------------------------------ balloons
def follow_balloon(balloon):
    """The same for a balloon: True when it was put onto the broken view or back."""
    from . import drawing

    try:
        kept = json.loads(drawing._get(balloon, BALLOON, "") or "{}")
    except ValueError:
        kept = {}
    doc = balloon.Document
    if kept:
        if drawing.alive(doc.getObject(kept.get("broken") or "")):
            return False
        return give_back_balloon(balloon)
    view = getattr(balloon, "SourceView", None)
    broken, shift = shift_of(view)
    if broken is None:
        return False
    values = [drawing._value(getattr(balloon, k)) for k in ("OriginX", "OriginY", "X", "Y")]
    data = {"view": view.Name, "broken": broken.Name, "at": values}
    drawing._add(balloon, "App::PropertyString", BALLOON, json.dumps(data, sort_keys=True))
    balloon.setEditorMode(BALLOON, 2)
    balloon.SourceView = broken
    balloon.OriginX, balloon.OriginY = _on_paper(view, shift, *values[:2])
    balloon.X, balloon.Y = _on_paper(view, shift, *values[2:])
    return True


def give_back_balloon(balloon):
    from . import drawing

    try:
        kept = json.loads(drawing._get(balloon, BALLOON, "") or "{}")
    except ValueError:
        return False
    view = balloon.Document.getObject(kept.get("view") or "")
    if view is None:
        return False
    setattr(balloon, BALLOON, "")
    balloon.SourceView = view
    balloon.OriginX, balloon.OriginY, balloon.X, balloon.Y = kept["at"]
    return True


# ------------------------------------------------------------------ centre marks
def marks_for(broken):
    """[(centre, radius)] on a broken view of the centre marks of the view it stands for."""
    from . import drawing

    view = drawing._get(broken, "Fission180BrokenOf", None)
    if not drawing.alive(view):
        return None
    shown, shift = shift_of(view)
    if shown is None:
        return None
    rounds = [(m["c"], m["r"]) for m in drawing.center_marks(view)]
    for x, y, r in drawing.auto_marks_of(view).get("marks", []):
        if not any(core._close(c, (x, y)) for c, _r in rounds):
            rounds.append(((x, y), r))
    found = [(shift.point(c), r) for c, r in rounds]
    return [(c, r) for c, r in found if c is not None]


def lines_for(broken):
    """[(p, q)] on a broken view of the centre lines of the view it stands for: those made with
    Centerline, the automatic ones and a straight centre mark pattern's. One that crosses the
    break runs on through it, as centre lines do."""
    from . import drawing, drawing_tools

    view = drawing._get(broken, "Fission180BrokenOf", None)
    shown, shift = shift_of(view) if drawing.alive(view) else (None, None)
    if shown is None:
        return None
    past = drawing.CENTER_EXTENSION / (drawing.scale_of(view) or 1.0)
    lines = [((a, b), (c, d)) for a, b, c, d in drawing.auto_marks_of(view).get("lines", [])]
    for line in drawing.centerlines_of(view):
        first, second = [edge.get("sig") or [] for edge in line["edges"]]
        if len(first) != 4 or len(second) != 4:
            continue
        p, q = first[:2], first[2:]
        r, s = second[:2], second[2:]
        if (q[0] - p[0]) * (s[0] - r[0]) + (q[1] - p[1]) * (s[1] - r[1]) < 0:
            r, s = s, r
        a = ((p[0] + r[0]) / 2.0, (p[1] + r[1]) / 2.0)
        b = ((q[0] + s[0]) / 2.0, (q[1] + s[1]) / 2.0)
        lines.append(_longer(a, b, past))
    for pattern in drawing_tools.mark_patterns(view):
        if pattern.get("kind") == "line":
            points = sorted(pattern["pts"])
            lines.append(_longer(points[0], points[-1], past + max(p[2] for p in points)))
    return [(shift.near(p), shift.near(q)) for p, q in lines]


def _longer(a, b, past):
    """A line from a to b, `past` longer at both ends."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / length * past, dy / length * past
    return (a[0] - ux, a[1] - uy), (b[0] + ux, b[1] + uy)


# ------------------------------------------------------------------ the break goes
def before_break_goes(broken):
    """Everything carried to `broken` back onto the view it stands for. Returns their names
    (they are not deleted with the break)."""
    from . import drawing

    view = drawing._get(broken, "Fission180BrokenOf", None)
    page = drawing.page_of(broken)
    if page is None or not drawing.alive(view):
        return []
    names = []
    for obj in drawing.annotations(page):
        try:
            if obj.TypeId == drawing.DIMENSION and track.aside(obj).get("broken") == broken.Name:
                if give_back(obj):
                    names.append(obj.Name)
            elif obj.TypeId == drawing.BALLOON and broken.Name in drawing._get(obj, BALLOON, ""):
                if give_back_balloon(obj):
                    names.append(obj.Name)
        except Exception as exc:
            warn("%s of %s: %s" % (getattr(obj, "Label", "?"), broken.Label, exc))
    return names
