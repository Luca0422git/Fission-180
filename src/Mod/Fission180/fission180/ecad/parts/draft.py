# SPDX-License-Identifier: LGPL-2.1-or-later
"""The drawing board for the footprint generators (packages.py): pads and lines in millimetres go in, a Footprint
comes out whose silk keeps off its pads, with courtyard, fab outline and texts. Also the land pattern sums of IPC-7351."""

import math

from .. import model as m
from ..place import cos_sin
from ..units import nm

SILK, FAB, YARD = 0.12, 0.10, 0.05  # line widths
SILK_GAP = 0.20  # from a silk line's edge to a pad
SILK_OUT = 0.11  # the silk line's middle runs this far outside the body
FRONT = ["F.Cu", "F.Mask", "F.Paste"]
THRU = ["*.Cu", "*.Mask"]


# ------------------------------------------------------------------------------------------- IPC-7351 sums
def rss(*values):
    return math.sqrt(sum(v * v for v in values))


def land(span, foot, wide, toe, heel, side, fab=0.1, place=0.05):
    """(middle, long, wide) of a pair of lands opposite each other: how far each land's middle is from the part's, its
    size along the lead and across. span, foot, wide: (least, most) of the part over its lead ends (L), of the lead's foot
    (T) and of the lead's width (W). toe, heel, side: the solder fillets aimed at."""
    spread = span[1] - span[0]
    inner = (span[0] - 2 * foot[1], span[1] - 2 * foot[0])  # S, between the heels
    slack = inner[1] - inner[0]
    likely = rss(spread, foot[1] - foot[0], foot[1] - foot[0])  # (not all worst cases at once)
    most = inner[1] - (slack - likely) / 2
    outside = span[0] + 2 * toe + rss(spread, fab, place)  # Z
    inside = most - 2 * heel - rss(likely, fab, place)  # G
    across = wide[0] + 2 * side + rss(wide[1] - wide[0], fab, place)  # X
    return (outside + inside) / 4, (outside - inside) / 2, across


def around(middle, tolerance):
    return middle - tolerance, middle + tolerance


def tidy(value, step=0.01):
    """Rounded to the land pattern's grid."""
    return round(round(value / step) * step, 6)


# ---------------------------------------------------------------------------------------------- the drawing
class Draft:
    """Everything in mm, x right, y DOWN (as the model). finish() makes the Footprint."""

    def __init__(self, name, description="", tags="", kind="smd", excess=0.25):
        self.made = m.Footprint(name=name, description=description, tags=tags, kind=kind)
        self.excess = excess  # the courtyard's distance
        self._silk = []  # [("line", p, q) | ("arc", c, r, from, to) | ("poly", points)]
        self._body = None  # x1, y1, x2, y2
        self._reach = []  # the points the courtyard must hold
        self._yard = None
        self.text_at = None  # where the fab's ${REFERENCE} goes
        self.text_room = None

    # -- pads
    def pad(self, number, x, y, w, h, **more):
        """An SMD pad. `corner`: the radius against the shorter side, at most 0.25 mm."""
        w, h = tidy(w), tidy(h)
        shape = more.pop("shape", "roundrect")
        one = m.Pad(
            number=str(number), kind=more.pop("kind", "smd"), shape=shape, x=nm(tidy(x, 0.001)), y=nm(tidy(y, 0.001)),
            width=nm(w), height=nm(h), layers=list(more.pop("layers", FRONT)),
        )
        if shape == "roundrect":
            one.corner = round(min(0.25, 0.25 / min(w, h)), 4)
        for key, value in more.items():
            setattr(one, key, value)
        self.made.pads.append(one)
        return one

    def thru(self, number, x, y, size, drill, shape="circle", high=None, slot=None, **more):
        """A plated hole. `high`: the pad's height where it is not round; `slot`: the hole's (then `drill` is its width)."""
        one = m.Pad(
            number=str(number), kind="thru", shape=shape, x=nm(tidy(x, 0.001)), y=nm(tidy(y, 0.001)),
            width=nm(size), height=nm(high or size), drill=nm(drill), drill_height=nm(slot) if slot else 0, layers=list(THRU),
        )
        if shape == "roundrect":
            one.corner = round(min(0.25, 0.25 / min(size, high or size)), 4)
        for key, value in more.items():
            setattr(one, key, value)
        self.made.pads.append(one)
        return one

    def pin(self, number, x, y, size, drill, first=False, high=None):
        """A through-hole lead's pad: round or oval, square-cornered for pin 1."""
        shape = "roundrect" if first else ("circle" if high in (None, size) else "oval")
        return self.thru(number, x, y, size, drill, shape, high)

    def hole(self, x, y, drill, slot=None):
        """A hole without copper."""
        one = self.thru("", x, y, drill, drill, "circle" if slot in (None, drill) else "oval", slot, slot)
        one.kind = "npth"
        return one

    # -- lines
    def fab(self, *points, closed=True):
        """A chain on the fab layer: the part itself."""
        points = [(nm(x), nm(y)) for x, y in points]
        self.made.graphics += [
            m.Graphic(kind="line", points=[a, b], width=nm(FAB), layer="F.Fab")
            for a, b in zip(points, points[1:] + points[:1] if closed else points[1:])
        ]

    def fab_circle(self, x, y, radius):
        self.made.graphics.append(m.Graphic(kind="circle", points=[(nm(x), nm(y)), (nm(x + radius), nm(y))], width=nm(FAB), layer="F.Fab"))
        self._reach += [(x - radius, y - radius), (x + radius, y + radius)]

    def fab_arc(self, x, y, radius, start, end):
        """Degrees counter-clockwise as seen."""
        turns = [math.radians(a) for a in (end, (start + end) / 2, start)]
        points = [(nm(tidy(x + radius * math.cos(a), 0.0001)), nm(tidy(y - radius * math.sin(a), 0.0001))) for a in turns]
        self.made.graphics.append(m.Graphic(kind="arc", points=points, width=nm(FAB), layer="F.Fab"))

    def silk(self, *points, closed=False):
        """A chain on the silk layer; the pieces on or beside a pad are left out."""
        chain = list(points) + ([points[0]] if closed else [])
        self._silk += [("line", a, b) for a, b in zip(chain, chain[1:])]

    def silk_arc(self, x, y, radius, start=0.0, end=360.0):
        """An arc, degrees counter-clockwise as seen; the pieces on a pad are left out."""
        self._silk.append(("arc", (x, y), radius, start, end))

    def mark(self, x, y, turn=0, size=0.45):
        """The filled triangle that shows pin 1. (x, y): its tip; turn 0: it points down (y+), 90: to the right."""
        half = size * 0.55
        corners = [(0, 0), (-half, -size), (half, -size)]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        self._silk.append(("poly", [(x + a * c + b * s, y - a * s + b * c) for a, b in corners]))

    def body(self, x1, y1, x2, y2, pin1=True, silk=True, out=SILK_OUT, bevel=None):
        """The part's outline: on fab with a bevel at the corner of pin 1 (top left), on silk around it."""
        self._body = (x1, y1, x2, y2)
        self._reach += [(x1, y1), (x2, y2)]
        if pin1:
            cut = bevel if bevel is not None else min(1.0, 0.25 * min(x2 - x1, y2 - y1))
            self.fab((x1 + cut, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1 + cut))
        else:
            self.fab((x1, y1), (x2, y1), (x2, y2), (x1, y2))
        if silk:
            self.silk((x1 - out, y1 - out), (x2 + out, y1 - out), (x2 + out, y2 + out), (x1 - out, y2 + out), closed=True)

    def reach(self, *points):
        """Further places the courtyard must hold."""
        self._reach += points

    def yard_circle(self, x, y, radius):
        """A round courtyard."""
        self._yard = (x, y, radius)

    # -- the end
    def finish(self):
        made = self.made
        boxes = [_pad_box(pad) for pad in made.pads]
        points = [(b[0], b[1]) for b in boxes] + [(b[2], b[3]) for b in boxes] + self._reach
        left, top = min(p[0] for p in points), min(p[1] for p in points)
        right, bottom = max(p[0] for p in points), max(p[1] for p in points)
        if self._yard:
            x, y, radius = self._yard
            left, top, right, bottom = x - radius, y - radius, x + radius, y + radius
            made.graphics.append(m.Graphic(kind="circle", points=[(nm(x), nm(y)), (nm(x + radius), nm(y))], width=nm(YARD), layer="F.CrtYd"))
        else:
            left, top = _down(left - self.excess), _down(top - self.excess)
            right, bottom = -_down(-right - self.excess), -_down(-bottom - self.excess)
            made.graphics.append(m.Graphic(kind="rect", points=[(nm(left), nm(top)), (nm(right), nm(bottom))], width=nm(YARD), layer="F.CrtYd"))
        silk = self._clipped()
        made.graphics += silk
        ys = [y / 1e6 for one in silk if one.kind != "arc" for _x, y in one.points]
        ys += [one.points[k][1] / 1e6 for one in silk if one.kind == "arc" for k in range(3)]
        high, low = min(ys + [top]), max(ys + [bottom])
        middle = (left + right) / 2
        style = m.TextStyle(height=nm(1), width=nm(1), thickness=nm(0.15))
        fab = m.TextStyle(height=nm(1), width=nm(1), thickness=nm(0.15))
        made.fields = [
            m.Field("Reference", "REF**", nm(tidy(middle)), nm(tidy(high - 0.85)), layer="F.SilkS", style=style),
            m.Field("Value", made.name, nm(tidy(middle)), nm(tidy(low + 0.85)), layer="F.Fab", style=fab),
        ]
        x1, y1, x2, y2 = self._body or (left, top, right, bottom)
        wide, tall = self.text_room or (x2 - x1, y2 - y1)
        turned = tall > wide * 1.2
        size = tidy(max(0.25, min(1.0, (max(wide, tall) - 0.2) / 4.2, (min(wide, tall) - 0.1) / 1.6)))
        x, y = self.text_at or ((x1 + x2) / 2, (y1 + y2) / 2)
        made.graphics.append(
            m.Graphic(kind="text", points=[(nm(tidy(x, 0.001)), nm(tidy(y, 0.001)))], text="${REFERENCE}", angle=90 if turned else 0, layer="F.Fab",
                      style=m.TextStyle(height=nm(size), width=nm(size), thickness=nm(tidy(max(0.04, size * 0.15)))))
        )
        return made

    def _clipped(self):
        """The silk without what lies on or near a pad or hole."""
        out = []
        away = SILK_GAP + SILK / 2
        pads = [_grown(pad, away) for pad in self.made.pads if pad.kind != "smd" or "F.Cu" in pad.layers]
        for one in self._silk:
            if one[0] == "line":
                (ax, ay), (bx, by) = one[1], one[2]
                long = math.hypot(bx - ax, by - ay)
                x1, x2, y1, y2 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
                near = [pad for pad in pads if pad[0] < x2 and pad[2] > x1 and pad[1] < y2 and pad[3] > y1]
                for start, end in _outside([_inside(pad, one[1], one[2]) for pad in near]):
                    if (end - start) * long < 0.15:
                        continue
                    ends = [(nm(tidy(ax + (bx - ax) * t, 0.001)), nm(tidy(ay + (by - ay) * t, 0.001))) for t in (start, end)]
                    out.append(m.Graphic(kind="line", points=ends, width=nm(SILK), layer="F.SilkS"))
            elif one[0] == "arc":
                out += self._clipped_arc(*one[1:], pads)
            else:
                out.append(m.Graphic(kind="poly", points=[(nm(tidy(x, 0.001)), nm(tidy(y, 0.001))) for x, y in one[1]], width=0, fill="solid", layer="F.SilkS"))
        return out

    def _clipped_arc(self, middle, radius, start, end, pads):
        def at(degrees):
            turn = math.radians(degrees)
            return middle[0] + radius * math.cos(turn), middle[1] - radius * math.sin(turn)

        def place(degrees):
            x, y = at(degrees)
            return nm(tidy(x, 0.0001)), nm(tidy(y, 0.0001))

        x, y = middle
        near = []
        for pad in pads:  # (the ring runs through the pad's box: its nearest point is inside, its farthest outside)
            dx, dy = max(pad[0] - x, 0, x - pad[2]), max(pad[1] - y, 0, y - pad[3])
            far = math.hypot(max(abs(pad[0] - x), abs(pad[2] - x)), max(abs(pad[1] - y), abs(pad[3] - y)))
            if math.hypot(dx, dy) < radius < far:
                near.append(pad)
        whole = abs(end - start) >= 360
        if not near:
            if whole:
                return [m.Graphic(kind="circle", points=[(nm(x), nm(y)), place(0)], width=nm(SILK), layer="F.SilkS")]
            return [m.Graphic(kind="arc", points=[place(end), place((start + end) / 2), place(start)], width=nm(SILK), layer="F.SilkS")]
        steps = max(8, int(abs(end - start)))
        turns = [start + (end - start) * k / steps for k in range(steps + 1)]
        free = [not any(_covers(pad, *at(turn)) for pad in near) for turn in turns]
        runs, now = [], []
        for turn, is_free in zip(turns, free):
            if is_free:
                now.append(turn)
            elif now:
                runs.append(now)
                now = []
        if now:
            if runs and free[0] and whole:  # (over the seam)
                runs[0] = [turn - 360 for turn in now[:-1]] + runs[0]
            else:
                runs.append(now)
        return [
            m.Graphic(kind="arc", points=[place(run[-1]), place((run[0] + run[-1]) / 2), place(run[0])], width=nm(SILK), layer="F.SilkS")
            for run in runs
            if len(run) > 2 and radius * math.radians(run[-1] - run[0]) > 0.15
        ]


def _down(value):
    return math.floor(round(value * 100, 4)) / 100


def pad_place(pad):
    """The middle of the pad's copper, half its sizes, the cosine and sine of its turn: mm."""
    c, s = cos_sin(pad.angle)
    ox, oy = pad.offset_x / 1e6, pad.offset_y / 1e6
    return pad.x / 1e6 + ox * c + oy * s, pad.y / 1e6 - ox * s + oy * c, pad.width / 2e6, pad.height / 2e6, c, s


def _pad_box(pad):
    x, y, w, h, c, s = pad_place(pad)
    a, b = w * abs(c) + h * abs(s), w * abs(s) + h * abs(c)
    return x - a, y - b, x + a, y + b


def _grown(pad, away):
    """What the clipping needs of a pad: its box grown by `away`, its place, whether it is round, `away`."""
    x1, y1, x2, y2 = _pad_box(pad)
    return x1 - away, y1 - away, x2 + away, y2 + away, pad_place(pad), pad.shape == "circle", away - 1e-6


def in_pad(place, x, y):
    """A point of the footprint in the frame of the pad's copper; `place`: pad_place()."""
    px, py, _w, _h, c, s = place
    x, y = x - px, y - py
    return x * c - y * s, x * s + y * c


def covers(pad, away, x, y):
    """The point is nearer to the pad's copper than `away`."""
    return _covers(_grown(pad, away), x, y)


def _covers(grown, x, y):
    place, is_round, away = grown[4:]
    x, y = in_pad(place, x, y)
    w, h = place[2:4]
    if is_round:
        return math.hypot(x, y) < w + away
    return math.hypot(max(0, abs(x) - w), max(0, abs(y) - h)) < away


def _inside(grown, a, b):
    """The part (start, end) of the line a-b that is too near to the pad; None when there is none."""
    place, is_round, away = grown[4:]
    ax, ay = in_pad(place, *a)
    bx, by = in_pad(place, *b)
    w, h = place[2:4]
    dx, dy = bx - ax, by - ay
    if is_round:
        radius = w + away
        square = dx * dx + dy * dy
        if not square:
            return None
        middle = -(ax * dx + ay * dy) / square
        rest = radius * radius - (ax * ax + ay * ay - middle * middle * square)
        if rest <= 0:
            return None
        half = math.sqrt(rest / square)
        low, high = middle - half, middle + half
    else:  # (the grown rectangle, its corners not rounded: a little more is cut)
        low, high = 0.0, 1.0
        for start, step, reach in ((ax, dx, w + away), (ay, dy, h + away)):
            if abs(step) < 1e-12:
                if abs(start) >= reach:
                    return None
                continue
            one, two = (-reach - start) / step, (reach - start) / step
            low, high = max(low, min(one, two)), min(high, max(one, two))
    return (max(0.0, low), min(1.0, high)) if low < high and high > 0 and low < 1 else None


def _outside(taken):
    """What is left of 0..1 without the pieces taken."""
    at, left = 0.0, []
    for start, end in sorted(one for one in taken if one):
        if start > at:
            left.append((at, start))
        at = max(at, end)
    if at < 1.0:
        left.append((at, 1.0))
    return left
