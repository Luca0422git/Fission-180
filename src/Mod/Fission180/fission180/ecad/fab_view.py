# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fabrication files to look at before they go out: read back from what was written (gerber_read.py shares nothing with the
writer), so what is seen is what the board house gets, not what the design says.

    sheets = read(made)                     [Sheet] of fab.make_all()'s {name: text}: copper first, then mask... and drill
    sheets[0].title, .kind, .side           "Copper, top", "copper", "top"
    sheets[0].prims()                       primitives as electronics_draw.py paints them, y down
    as_made(sheets, "top", mask="#...")     [(name, colour, primitives)]: the board as it comes back from the maker
    look(design)                            the colours of its mask and silkscreen

    order = Order(design)                   what a window needs that shows the files before they are written
    order.look_over(progress, cancel)       the checks; order.problems, order.notes, order.summary
    made, report = order.files("jlcpcb", ("gerber", "drill", "bom"))
"""

from dataclasses import dataclass, field

from . import fab, gerber_read, items, poly
from .index import Grid
from ..i18n import tr

ERROR = 5_000  # nm a round edge may be off in the picture
KINDS = {  # the X2 file function: (our kind, what a person calls it)
    "Copper": ("copper", tr("Copper")), "Soldermask": ("mask", tr("Solder mask")), "Paste": ("paste", tr("Solder paste")),
    "Legend": ("silk", tr("Silkscreen")), "Profile": ("edge", tr("Board outline")), "Glue": ("glue", tr("Glue")),
    "AssemblyDrawing": ("assembly", tr("Assembly drawing")), "Plated": ("drill", tr("Holes with copper")),
    "NonPlated": ("drill", tr("Bare holes")), "MixedPlating": ("drill", tr("Holes")),
}  # fmt: skip
ORDER = ("copper", "mask", "silk", "paste", "edge", "drill", "glue", "assembly", "other")
SIDES = {"Top": "top", "Bot": "bottom", "Inr": "inner"}
ROLES = {"mask": ".Mask", "paste": ".Paste", "silk": ".SilkS", "glue": ".Adhes", "assembly": ".Fab"}
MASKS = {
    "green": "#1f6b3a", "blue": "#1d4fa0", "red": "#a32828", "black": "#25282c", "white": "#e9ebe6", "yellow": "#c9a21d",
    "purple": "#5a2a86",
}  # fmt: skip
SILKS = {"white": "#f4f4ee", "black": "#1b1c1e", "yellow": "#e8d24a"}
COPPER, BASE = "#d9a441", "#6e6340"  # bare copper, and the board without copper and mask


@dataclass
class Sheet:
    name: str  # of the file
    kind: str
    side: str  # "top", "bottom", "inner", ""
    title: str
    layer: object  # gerber_read.Layer
    number: int = 0  # copper: which one from the top
    _prims: list = field(default=None, repr=False)

    @property
    def problems(self):
        return self.layer.problems

    @property
    def role(self):
        """The colour: a role of the palette (electronics_draw.py)."""
        if self.kind == "copper":
            return {"top": "F.Cu", "bottom": "B.Cu"}.get(self.side) or "In%d.Cu" % max(1, self.number - 1)
        if self.kind in ROLES:
            return ("B" if self.side == "bottom" else "F") + ROLES[self.kind]
        return {"edge": "Edge.Cuts", "drill": "npth" if "Bare" in self.title else "via"}.get(self.kind, "Dwgs.User")

    def prims(self):
        """[("line", points, width, None), ("area", rings, None)]; what the file takes away again is cut out."""
        if self._prims is None:
            if all(one.dark for one in self.layer.items):
                self._prims = [prim for one in self.layer.items for prim in _prims(one)]
            else:
                self._prims = [("area", [_down(ring) for ring in polygon], None) for polygon in _painted(self.layer.items)]
        return self._prims


def _down(ring):
    return [(x, -y) for x, y in ring]


def _prims(item):
    if isinstance(item, gerber_read.Stroke) and item.width:
        return [("line", _down(item.points(ERROR)), item.width, None)]
    return [("area", [_down(ring) for ring in polygon], None) for polygon in item.polygons(ERROR)]


def _painted(items_):
    """What is left when things are painted and taken away in the file's order, as polygons."""
    whole, now, dark = [], [], True
    for one in list(items_) + [None]:
        if one is None or one.dark != dark:
            whole = poly.union(whole, now) if dark else poly.difference(whole, now)
            now = []
            if one is None:
                return whole
            dark = one.dark
        now += one.polygons(ERROR)


def _on_side(title, side):
    if side == "top":
        return tr("{what}, top", what=title)
    if side == "bottom":
        return tr("{what}, bottom", what=title)
    return tr("{what}, inner", what=title) if side else title + ", "


def read(made):
    """[Sheet] of the Gerber and drill files among {name: text}, in the order a person looks at them."""
    out = []
    for name, text in made.items():
        if not isinstance(text, str):
            continue  # (a drawing)
        try:
            layer = gerber_read.read(text)
        except gerber_read.NotGerber:
            continue  # (the lists of parts, the job file)
        what = layer.function.split(",")
        kind, title = KINDS.get(what[0], ("other", ""))
        side = next((SIDES[one] for one in what if one in SIDES), "")
        number = 0
        if kind == "copper":
            number = int(what[1][1:]) if len(what) > 1 and what[1][1:].isdigit() else 0
            title = tr("{what}, inside, layer {number}", what=title, number="%d" % number) if side == "inner" else _on_side(title, side)
        elif kind == "drill" and what[-1] in ("Blind", "Buried"):
            title = tr("{what}, layer {first} to {last}", what=title, first=what[1], last=what[2])
        elif side and title:
            title = _on_side(title, side)
        out.append(Sheet(name, kind, side, title or name, layer, number))
    out.sort(key=lambda one: (ORDER.index(one.kind), one.number, one.side == "bottom", one.name))
    return out


def outline(sheets):
    """The board's shape as polygons (y down), put together from the lines of the outline's file; [] when they do not close."""
    chains = []
    for sheet in sheets:
        if sheet.kind == "edge":
            chains += [(_down(one.points(ERROR)), "") for one in sheet.layer.items if isinstance(one, gerber_read.Stroke)]
    rings, _problems = items.join(chains)
    return items.nested(rings)[0] if rings else []


def _within(x, y, polygons):
    inside = False
    for polygon in polygons:
        for ring in polygon:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                    inside = not inside
    return inside


def _joined(polygons):
    """The same area without overlaps. Only what lies near something else is worked out: most openings stand alone."""
    grid, boxes = Grid(), [poly.bounds([one]) for one in polygons]
    for number, box in enumerate(boxes):
        grid.add(number, box)
    left, out = set(range(len(polygons))), []
    while left:
        group, todo = [], [left.pop()]
        while todo:
            one = todo.pop()
            group.append(one)
            near = grid.near(boxes[one]) & left
            left -= near
            todo += near
        found = [polygons[one] for one in group]
        out += found if len(found) == 1 else poly.union(found)
    return out


def covered(board, openings):
    """[rings]: the board without its openings, as one area for even-odd painting. `openings` may overlap and reach over the edge."""
    openings = _joined([polygon for polygon in openings if polygon])
    edges = Grid()
    lines = [(a, b) for polygon in board for ring in polygon for a, b in zip(ring, ring[1:] + ring[:1])]
    for number, (a, b) in enumerate(lines):
        edges.add(number, (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
    over, holes = [], []
    for one in openings:
        if edges.near(poly.bounds([one])):
            over.append(one)
        elif _within(*one[0][0], board):
            holes.append(one)
    if over:
        board = poly.difference(board, over)
    return [ring for polygon in list(board) + holes for ring in polygon]


def as_made(sheets, side="top", mask="", silk=""):
    """The board seen from one side as it comes back: [(name, colour, primitives)], what lies lowest first. [] without a
    closed outline. The solder mask lets the copper under it shine through."""
    board = outline(sheets)
    if not board:
        return []
    of = lambda kind: [one for one in sheets if one.kind == kind and one.side == side]  # noqa: E731
    shape = [ring for polygon in board for ring in polygon]
    out = [("base", BASE, [("area", shape, None)])]
    out.append(("copper", COPPER, [prim for one in of("copper") for prim in one.prims()]))
    masks = of("mask")
    if masks:
        cut = [[_down(ring) for ring in polygon] for one in masks for item in one.layer.items for polygon in item.polygons(ERROR)]
        out.append(("mask", (mask or MASKS["green"]) + "bc", [("area", covered(board, cut), None)]))
    out.append(("silk", silk or SILKS["white"], [prim for one in of("silk") for prim in one.prims()]))
    # (blind and buried holes that do not come out on this side are left out)
    last = max((one.number for one in sheets if one.kind == "copper"), default=0)
    end = str(1 if side == "top" else last)
    holes = [one for one in sheets if one.kind == "drill" and end in one.layer.function.split(",")[1:3]]
    out.append(("holes", "paper", [prim for one in holes for prim in one.prims()]))
    return out


def look(design):
    """(mask colour, silkscreen colour) as "#rrggbb", of the board's layer stack."""
    found = {"mask": MASKS["green"], "silk": SILKS["white"]}
    for one in design.board.stack:
        for kind, known in (("mask", MASKS), ("silk", SILKS)):
            if kind in one.kind.lower() and one.color:
                colour = one.color.strip().lower()
                found[kind] = known.get(colour) or (colour[:7] if colour.startswith("#") and len(colour) >= 7 else found[kind])
    return found["mask"], found["silk"]


class Order:
    """One board on its way to its maker: filled and checked once, its files made for the maker and the kinds asked for. What
    was made is kept, so that a click in the window does not make everything again. The design itself is not changed."""

    KINDS = ("gerber", "drill", "bom", "positions")

    def __init__(self, design, name=""):
        self.name = name or design.name
        self._base = fab.Report()
        self.design = fab.filled(design, self._base)
        self._state = items.Items(self.design.board)
        self.summary = fab.summary(self.design, self._state)
        self._made = {}
        self._sheets, self._seen = {}, {}

    @staticmethod
    def _key(house, *kinds):
        """What is made alike for several houses is made once: so far that is all but the lists' columns."""
        own = {kind: getattr(fab.HOUSES[house], kind, {}) for kind in kinds}
        return tuple((kind, repr(how)) for kind, how in own.items())

    def sheets(self, house=""):
        """The Gerber and drill files read back."""
        key = self._key(house, "gerber", "drill")
        if key not in self._sheets:
            self._sheets[key] = read(self.files(house, ("gerber", "drill"))[0])
        return self._sheets[key]

    def as_made(self, side, house=""):
        """as_made() of them in the board's own colours."""
        key = self._key(house, "gerber", "drill") + (side,)
        if key not in self._seen:
            self._seen[key] = as_made(self.sheets(house), side, *look(self.design))
        return self._seen[key]

    @property
    def problems(self):
        return self._base.problems

    @property
    def notes(self):
        return self._base.notes

    @property
    def check_stopped(self):
        return self._base.check_stopped

    def look_over(self, progress=None, cancel=None, seconds=0):
        fab.look_over(self.design, self._base, self._state, seconds, progress, cancel)

    def files(self, house="", kinds=KINDS):
        """({name: content}, fab.Report) of these kinds, in the order of KINDS; what the checks said is in the report."""
        report = fab.Report(problems=list(self.problems), notes=list(self.notes), summary=self.summary)
        report.open_connections, report.rule_errors = self._base.open_connections, self._base.rule_errors
        report.schematic_errors, report.differences = self._base.schematic_errors, self._base.differences
        report.check_stopped = self.check_stopped
        out = {}
        for kind in self.KINDS:
            if kind not in kinds:
                continue
            key = self._key(house, kind)
            if key not in self._made:
                how = fab.Options(house=house, parts=(kind,), name=self.name, check=False, facts=False)
                self._made[key] = fab.make_all(self.design, how)
            made, told = self._made[key]
            out.update(made)
            report.notes += [one for one in told.notes if one not in report.notes]
            report.upload += told.upload
        return out, report
