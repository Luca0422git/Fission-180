# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the AI's drawing tools work out before they call the drawing code (wave 8,
ai-drawing; fission180/ai/actions/drawing_actions.py): where a thing goes when the AI gave no
place (a free spot on the sheet, a dimension's text just outside its view, an ordinate's
line), which end a baseline starts from, how a drawing's elements are described back to the
AI. A person decides these with the mouse; an AI without a picture needs sensible defaults.

Pure Python: no FreeCAD, no Qt (unit tests: Fission180Tests/unit/test_ai_drawing_tools.py).
Coordinates: "page" = mm on the sheet from its bottom left corner; "local" = a view's own
mm (model size, from the view's centre, y up), as drawing.page_to_local gives them.
"""

import math

GAP = 8.0  # mm on the sheet between a view's outline and a dimension's text placed for it
STACK = 8.0  # mm between dimensions stacked on one side (Fusion's Baseline spacing)
FREE_MARGIN = 10.0  # mm kept free round a view placed on a free spot


# -- rectangles ------------------------------------------------------------------------------------
def overlaps(a, b, margin=0.0):
    """Two rectangles (x0, y0, x1, y1) overlap (closer than margin)."""
    return not (
        a[2] + margin <= b[0]
        or b[2] + margin <= a[0]
        or a[3] + margin <= b[1]
        or b[3] + margin <= a[1]
    )


def segments_cross(a, b, p, q):
    """True when the line a-b crosses p-q (touching at an end does not count)."""

    def side(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])

    return side(a, b, p) * side(a, b, q) < -1e-9 and side(p, q, a) * side(p, q, b) < -1e-9


def free_spot(area, blocked, size, prefer=None, step=5.0, margin=FREE_MARGIN):
    """The centre of a free place for a w x h rectangle inside `area` (x0, y0, x1, y1), away
    from every `blocked` rectangle by `margin`; the free place nearest `prefer` (default the
    area's top left), or None when there is none."""
    w, h = size
    x0, y0, x1, y1 = area
    if w > x1 - x0 or h > y1 - y0:
        return None
    if prefer is None:
        prefer = (x0 + w / 2.0, y1 - h / 2.0)
    best = None
    nx = int((x1 - x0 - w) / step) + 1
    ny = int((y1 - y0 - h) / step) + 1
    for i in range(nx + 1):
        cx = min(x0 + w / 2.0 + i * step, x1 - w / 2.0)
        for j in range(ny + 1):
            cy = min(y0 + h / 2.0 + j * step, y1 - h / 2.0)
            rect = (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)
            if any(overlaps(rect, b, margin) for b in blocked):
                continue
            d = math.hypot(cx - prefer[0], cy - prefer[1])
            if best is None or d < best[0]:
                best = (d, (cx, cy))
    return best[1] if best else None


# -- laying out views ----------------------------------------------------------------------------
VIEW_GAP = 20.0  # mm of paper between a view and the views projected from it
# a projected view's side of its parent in third angle projection (first angle: mirrored)
SIDES = {
    "Top": (0, 1),
    "Bottom": (0, -1),
    "Right": (1, 0),
    "Left": (-1, 0),
    "FrontTopRight": (1, 1),
    "FrontTopLeft": (-1, 1),
    "FrontBottomRight": (1, -1),
    "FrontBottomLeft": (-1, -1),
}


def side_of(kind, projection):
    sx, sy = SIDES.get(kind, (1, 0))
    if projection == "First angle":
        return -sx, -sy
    return sx, sy


def projected_offset(parent_size, child_size, kind, projection, scale, gap=VIEW_GAP):
    """(dx, dy) on the sheet from a parent view's centre to a projected view's, both sizes
    (w, h) at 1:1: side by side with `gap` mm of paper between them."""
    sx, sy = side_of(kind, projection)
    dx = sx * ((parent_size[0] + child_size[0]) / 2.0 * scale + gap)
    dy = sy * ((parent_size[1] + child_size[1]) / 2.0 * scale + gap)
    return dx, dy


def layout_views(base_size, children, projection, area, scales, gap=VIEW_GAP, at=None):
    """A base view and its projected views on the sheet. base_size and each child's size
    (w, h) at 1:1; children [(kind, size)]; scales: the scales to try, largest first (the
    first one at which the block fits `area` is taken, else the last); at: where the base
    view must stay (None: the block is centred in the area). Returns {"scale", "base":
    (x, y), "children": [(x, y)], "fits"}."""
    x0, y0, x1, y1 = area
    chosen = None
    for scale in scales:
        offsets = [
            projected_offset(base_size, size, kind, projection, scale, gap)
            for kind, size in children
        ]
        rects = [
            (
                -base_size[0] * scale / 2.0,
                -base_size[1] * scale / 2.0,
                base_size[0] * scale / 2.0,
                base_size[1] * scale / 2.0,
            )
        ]
        for (dx, dy), (_kind, size) in zip(offsets, children):
            w, h = size[0] * scale / 2.0, size[1] * scale / 2.0
            rects.append((dx - w, dy - h, dx + w, dy + h))
        bx0 = min(r[0] for r in rects)
        by0 = min(r[1] for r in rects)
        bx1 = max(r[2] for r in rects)
        by1 = max(r[3] for r in rects)
        if at is not None:
            fits = at[0] + bx0 >= x0 and at[0] + bx1 <= x1 and at[1] + by0 >= y0
            fits = fits and at[1] + by1 <= y1
            base = tuple(at)
        else:
            fits = bx1 - bx0 <= x1 - x0 and by1 - by0 <= y1 - y0
            base = ((x0 + x1) / 2.0 - (bx0 + bx1) / 2.0, (y0 + y1) / 2.0 - (by0 + by1) / 2.0)
        chosen = {
            "scale": scale,
            "base": base,
            "children": [(base[0] + dx, base[1] + dy) for dx, dy in offsets],
            "fits": fits,
        }
        if fits:
            break
    return chosen


# -- dimensions ------------------------------------------------------------------------------------
def element_point(info):
    """A representative local point of an element (a line's middle, a circle's centre)."""
    kind = info.get("kind")
    if kind == "line":
        (x1, y1), (x2, y2) = info["p1"], info["p2"]
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
    if kind in ("circle", "arc"):
        return tuple(info["center"])
    if kind == "vertex":
        return tuple(info["point"])
    return (0.0, 0.0)


def _sign(v):
    return -1.0 if v < 0 else 1.0


def linear_axis(infos, use_centers=()):
    """DistanceX or DistanceY for a 'linear' dimension between two points or of one line:
    the axis along which they are farther apart (Fusion follows the mouse; an AI without
    one gets the plain reading)."""
    pts = []
    for i, info in enumerate(infos):
        if info.get("kind") == "line" and len(infos) == 1:
            pts = [tuple(info["p1"]), tuple(info["p2"])]
            break
        pts.append(element_point(info))
    if len(pts) < 2:
        return "DistanceX"
    dx, dy = abs(pts[1][0] - pts[0][0]), abs(pts[1][1] - pts[0][1])
    return "DistanceX" if dx >= dy else "DistanceY"


TEXT_WIDE = 0.62 * 3.5  # mm on the sheet, how wide a letter of a dimension is on the whole
TEXT_ROOM = 2.0  # mm a text keeps from the extension lines on each side of it
TEXT_PAST = 6.0  # mm from the end of a short size to its text beside it (an arrow is between)


def text_middle(low, high, letters, scale):
    """Where along its line a size's text stands (local): in the middle, or beside the lower end
    when it does not fit between the extension lines ("2.75" of a thin plate stood across them)."""
    wide = TEXT_WIDE * letters
    if (high - low) * (scale or 1.0) >= wide + 2.0 * TEXT_ROOM or letters < 1:
        return (low + high) / 2.0
    return low - (TEXT_PAST + wide / 2.0) / (scale or 1.0)


def _span(infos, axis):
    """The least and the largest coordinate along an axis of what is measured."""
    if len(infos) == 1 and infos[0].get("kind") == "line":
        ends = [infos[0]["p1"][axis], infos[0]["p2"][axis]]
    else:
        ends = [element_point(i)[axis] for i in infos] or [0.0]
    return min(ends), max(ends)


def dimension_place(dim_type, infos, extent, scale, taken=()):
    """Where a dimension's text goes when the AI gave no place: just outside the view (its
    half extent `extent` in local mm) on the side of what it measures, 8 mm on the sheet
    away, one more step out for each text already on that line (`taken`: local points of
    the view's other dimension texts). Returns a local point."""
    hw, hh = extent
    s = scale or 1.0
    gap = GAP / s
    step = STACK / s
    pts = [element_point(i) for i in infos] or [(0.0, 0.0)]
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    if dim_type in ("Diameter", "Radius"):
        info = infos[0]
        r = float(info.get("radius", 0.0))
        cx, cy = info.get("center", (mx, my))
        d = math.hypot(cx, cy)
        ux, uy = (cx / d, cy / d) if d > 1e-9 else (math.sqrt(0.5), math.sqrt(0.5))
        place = [cx + ux * (r + gap), cy + uy * (r + gap)]
        axis = None
    elif dim_type == "DistanceX":
        side = _sign(my) if abs(my) > 1e-9 else -1.0
        place = [mx, side * (hh + gap)]
        axis = 1
    elif dim_type == "DistanceY":
        side = _sign(mx) if abs(mx) > 1e-9 else 1.0
        place = [side * (hw + gap), my]
        axis = 0
    else:
        d = math.hypot(mx, my)
        ux, uy = (mx / d, my / d) if d > 1e-9 else (0.0, 1.0)
        place = [mx + ux * gap * 1.5, my + uy * gap * 1.5]
        axis = None
    if axis is not None:
        low, high = _span(infos, 1 - axis)
        if high - low > 1e-9:
            place[1 - axis] = text_middle(low, high, len("%.6g" % round(high - low, 3)), s)
        out = _sign(place[axis])
        for _ in range(40):
            near = any(abs(t[axis] - place[axis]) < step * 0.5 for t in taken)
            if not near:
                break
            place[axis] += out * step
    return tuple(place)


def dimension_spots(dim_type, infos, extent, scale, first):
    """Where a dimension's text may go when its first place (`first`, a local point) is taken:
    the same line further out, then the other side; round ones all round their circle."""
    hw, hh = extent
    gap, step = GAP / (scale or 1.0), STACK / (scale or 1.0)
    spots = [tuple(first)]
    if dim_type in ("DistanceX", "DistanceY"):
        axis = 1 if dim_type == "DistanceX" else 0
        half = hh if axis else hw
        out = _sign(first[axis])
        for side in (out, -out):
            for n in range(6):
                spot = list(first)
                spot[axis] = side * (half + gap + n * step)
                spots.append(tuple(spot))
    elif dim_type in ("Diameter", "Radius"):
        info = infos[0]
        cx, cy = info.get("center", (0.0, 0.0))
        r = float(info.get("radius", 0.0))
        way = math.atan2(first[1] - cy, first[0] - cx)
        for far in (1.0, 1.8, 2.8, 4.0):
            for turn in (0, 20, -20, 40, -40, 65, -65, 90, -90, 120, -120, 150, -150, 180):
                a = way + math.radians(turn)
                spots.append((cx + math.cos(a) * (r + gap * far), cy + math.sin(a) * (r + gap * far)))
    else:
        for far in (1.3, 1.6, 2.0, -1.0, -1.3):
            spots.append((first[0] * far, first[1] * far))
    return spots


def symbol_spots(start, first):
    """Where a symbol or a note may go when its first place is taken: round its edge point,
    nearest to that first place, then further out."""
    reach = math.hypot(first[0] - start[0], first[1] - start[1]) or GAP
    way = math.atan2(first[1] - start[1], first[0] - start[0])
    spots = [tuple(first)]
    for far in (1.0, 1.5, 2.1, 3.0):
        for turn in (0, 25, -25, 50, -50, 75, -75, 105, -105, 135, -135, 165, -165):
            a = way + math.radians(turn)
            spots.append((start[0] + math.cos(a) * reach * far, start[1] + math.sin(a) * reach * far))
    return spots


def baseline_start(points, targets):
    """Which end of a base dimension Baseline measures from: the one farther from the new
    points (so each new dimension spans the old one); Chain goes on from the nearer one.
    points: the base dimension's two ends; targets: the new points. Returns 0 or 1."""
    if not targets:
        return 0
    tx = sum(t[0] for t in targets) / len(targets)
    ty = sum(t[1] for t in targets) / len(targets)
    d0 = math.hypot(points[0][0] - tx, points[0][1] - ty)
    d1 = math.hypot(points[1][0] - tx, points[1][1] - ty)
    return 0 if d0 >= d1 else 1


def ordinate_lines(view_rect, axis, at=None, gap=GAP):
    """Where the values of an ordinate set go (page mm): x values on a level line below
    the view (its y), y values on an upright line left of it (its x); `at` [x, y] puts them
    through that point instead."""
    x0, y0, x1, y1 = view_rect
    if axis == "x":
        return at[1] if at is not None else y0 - gap
    return at[0] if at is not None else x0 - gap


def outward(view_rect, point, distance):
    """A page point `distance` mm from `point`, away from the middle of the view's
    rectangle (where a leader's text or a symbol goes by default)."""
    cx = (view_rect[0] + view_rect[2]) / 2.0
    cy = (view_rect[1] + view_rect[3]) / 2.0
    dx, dy = point[0] - cx, point[1] - cy
    d = math.hypot(dx, dy)
    if d < 1e-9:
        dx, dy, d = 1.0, 1.0, math.sqrt(2.0)
    return (point[0] + dx / d * distance, point[1] + dy / d * distance)


# -- describing -----------------------------------------------------------------------------------
def r(value, digits=3):
    """A number rounded for an answer (no -0)."""
    out = round(float(value), digits)
    return 0.0 if out == 0 else out


def element_text(info):
    """One line naming an element the way an AI picks it again."""
    kind = info.get("kind")
    if kind == "line":
        (x1, y1), (x2, y2) = info["p1"], info["p2"]
        return "line (%g, %g)-(%g, %g)" % (r(x1), r(y1), r(x2), r(y2))
    if kind in ("circle", "arc"):
        cx, cy = info["center"]
        return "%s R%g at (%g, %g)" % (kind, r(info["radius"]), r(cx), r(cy))
    if kind == "vertex":
        return "point (%g, %g)" % (r(info["point"][0]), r(info["point"][1]))
    return kind or "?"


def scale_text(scale):
    try:
        if scale >= 1:
            return "%g:1" % scale
        return "1:%g" % round(1.0 / scale, 6)
    except Exception:
        return str(scale)


TOLERANCE_NAMES = {
    "none": "None",
    "symmetric": "Symmetric",
    "deviation": "Deviation",
    "limits": "Limits",
    "fit": "Fit",
}
FIT_DISPLAY_NAMES = {
    "class": "Class",
    "class_and_tolerances": "Class and tolerances",
    "limits": "Limits",
    "fit": "Fit",
}


def dimension_settings(args, current):
    """The Dimension dialog's settings (drawing_dims_core.DEFAULTS keys) after an
    edit_drawing_dimension call: `current` changed by the AI's arguments."""
    out = dict(current)
    for key in ("override", "prefix", "suffix", "precision", "tol_precision"):
        if key in args:
            out[key] = args[key]
    if "tolerance" in args:
        out["tolerance"] = TOLERANCE_NAMES[args["tolerance"]]
    for key in ("upper", "lower"):
        if key in args:
            out[key] = float(args[key])
    if out.get("tolerance") == "Symmetric" and "upper" in args and "lower" not in args:
        out["lower"] = -abs(float(args["upper"]))
    if "fit" in args:
        fit = str(args["fit"]).strip().replace(" ", "")
        if "/" not in fit and fit:
            # one class: the dimension is that member (H7: a hole; g6: a shaft); the
            # dialog's fit always names both, the other side is the basic one of that grade
            grade = "".join(c for c in fit if c.isdigit())
            if fit[:1].isupper():
                fit, out["fit_member"] = "%s/h%s" % (fit, grade), "Hole"
            else:
                fit, out["fit_member"] = "H%s/%s" % (grade, fit), "Shaft"
        out["fit"] = fit
    if "fit_member" in args:
        out["fit_member"] = args["fit_member"].capitalize()
    if "fit_display" in args:
        out["fit_display"] = FIT_DISPLAY_NAMES[args["fit_display"]]
    for key in ("basic", "reference"):
        if key in args:
            out[key] = bool(args[key])
    for key, name in VALUE_NAMES.items():
        if key in args:
            on = "Show" if args[key] else "Hide"
            out[name] = args[key] if key == "alternate_precision" else on
    return out


# the AI's names of how a value is written -> drawing_dims_core's
VALUE_NAMES = {
    "leading_zeros": "leading",
    "trailing_zeros": "trailing",
    "show_units": "units_shown",
    "alternate_units": "alternate",
    "alternate_precision": "alt_precision",
}
DOCUMENT_NAMES = dict(
    VALUE_NAMES,
    text_height="text",
    line_width="line",
    precision="linear",
    angular_precision="angular",
)
PROJECTIONS = {"first_angle": "First angle", "third_angle": "Third angle", "by_standard": ""}


def document_settings(args):
    """drawing_settings.py's settings from a drawing_sheet document_settings call."""
    out = {name: args[key] for key, name in DOCUMENT_NAMES.items() if key in args}
    if "projection" in args:
        out["projection"] = PROJECTIONS[args["projection"]]
    if "inch_fractions" in args:
        out["fraction"] = "" if args["inch_fractions"] == "off" else args["inch_fractions"]
    if "dimension_text" in args:
        way = args["dimension_text"]
        out["layout"] = "" if way == "by_standard" else way.capitalize()
    return out


# -- a view's elements in get_drawing --------------------------------------------------------------
LISTED = 12  # from so many elements on: grouped by kind, without the word "kind" in every row
FORM = "line [x1,y1,x2,y2]; circle, arc [x,y,radius]; pick with kind and near"


def _on_line(point, line, tol=2e-3):
    (x1, y1), (x2, y2) = line["p1"], line["p2"]
    dx, dy = x2 - x1, y2 - y1
    length = (dx * dx + dy * dy) ** 0.5
    if length < tol:
        return False
    along = ((point[0] - x1) * dx + (point[1] - y1) * dy) / length
    off = abs((point[0] - x1) * dy - (point[1] - y1) * dx) / length
    return off <= tol and -tol <= along <= length + tol


def _covers(big, small):
    """Whether `small` lies on `big` (a hidden edge behind a seen one: nobody picks it, a pick
    there takes the seen one)."""
    if big["kind"] == "line" and small["kind"] == "line":
        return _on_line(small["p1"], big) and _on_line(small["p2"], big)
    if big["kind"] in ("circle", "arc") and small["kind"] in ("circle", "arc"):
        same = abs(big["radius"] - small["radius"]) < 2e-3 and all(
            abs(a - b) < 2e-3 for a, b in zip(big["center"], small["center"])
        )
        return same and big["kind"] in ("circle", small["kind"])
    return False


def without_repeats(elements):
    """The elements without the hidden ones that lie on a seen one or on a longer hidden one."""
    seen = [e for e in elements if not e.get("hidden")]
    hidden = [e for e in elements if e.get("hidden")]
    size = lambda e: (  # noqa: E731
        abs(e["p1"][0] - e["p2"][0]) + abs(e["p1"][1] - e["p2"][1])
        if e["kind"] == "line"
        else e.get("radius", 0)
    )
    kept = []
    for e in sorted(hidden, key=size, reverse=True):
        if not any(_covers(other, e) for other in seen + kept):
            kept.append(e)
    names = {id(e) for e in kept}
    return seen + [e for e in hidden if id(e) in names]


def _grouped(elements):
    out = {}
    for e in elements:
        if e["kind"] == "line":
            out.setdefault("line", []).append(list(e["p1"]) + list(e["p2"]))
        elif e["kind"] in ("circle", "arc"):
            out.setdefault(e["kind"], []).append(list(e["center"]) + [e["radius"]])
        else:
            out["other_curves"] = out.get("other_curves", 0) + 1
    return out


def short_elements(elements):
    """get_drawing's elements of one view: rows as they are while they are few, else the
    coordinates grouped by kind, the hidden ones apart. A view of an assembly was 8,700
    characters, 6,000 of them hidden pieces of seen lines (blind round 2)."""
    elements = without_repeats(elements)
    if len(elements) < LISTED:
        return elements
    out = _grouped([e for e in elements if not e.get("hidden")])
    hidden = _grouped([e for e in elements if e.get("hidden")])
    if hidden:
        out["hidden"] = hidden
    out["form"] = FORM
    return out


def other_points(points, elements):
    """The view's points that are no end or centre of a listed element."""
    known = set()
    for e in elements:
        for key in ("p1", "p2", "center"):
            if key in e:
                known.add(tuple(e[key]))
    return [list(p) for p in points if tuple(p) not in known]
