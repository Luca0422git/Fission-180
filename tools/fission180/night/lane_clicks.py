# SPDX-License-Identifier: LGPL-2.1-or-later
"""A recipe made by hand: a real pointer and a real keyboard in Fission 180's window (README.md).

The same doings as lane_tools.Lane. Sizes are typed. A place in a sketch is where the pointer let go, to a pixel: it is
read off the sketch and written into the recipe, so that the maths calculates with the very same place. The part is
turned until the spot to click shows; what lights up under the pointer is looked at before the click, as a person does."""

import math
import os
import re

import FreeCAD as App
import FreeCADGui as Gui
import numpy as np
import Part
from PySide import QtCore

import recipe as recipes
import sums
from fission180 import taskui
from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import bodies_steps, shell_draft_steps
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.gui import widget_input as w_
from Fission180Tests.gui import x_input as x
from lane_tools import Lane as Tools
from lane_tools import Refused

V = App.Vector
WAYS = [(1, -1, 1), (-1, -1, 1), (1, 1, 1), (-1, 1, 1), (1, -1, -1), (-1, -1, -1), (1, 1, -1), (-1, 1, -1)]
WAYS += [(1, -2, 4), (-1, 2, 4), (1, -2, -4), (-1, 2, -4), (4, -1, 2), (-4, 1, 2), (4, 1, -2), (-4, -1, -2), (1, -4, 2), (-1, 4, 2),
         (-1, -4, -2), (1, 4, -2), (0.3, -0.4, 5), (0.3, -0.4, -5), (5, -0.3, 0.4), (-5, -0.3, 0.4), (0.3, -5, 0.4), (0.3, 5, 0.4)]


def _names():
    """{title in the timeline: the step's own name}"""
    return {item.display: item.name for item in ti.tl().items()}


def _count(text):
    """How many a row of the dialog says are selected."""
    return int(re.search(r"\d+", text).group()) if re.search(r"\d+", text) else 0


def _vec(plane, u, v, w):
    return V(*(float(c) for c in sums.world(plane, np.array([u]), np.array([v]), np.array([w]))[0]))


class Lane:
    can_window = True

    def __init__(self, folder):
        self.folder, self.name = folder, None
        self.titles, self.sketches, self.sign, self.typed = {}, {}, {}, {}
        self.called = {}  # {a step's own name: its title in the timeline before the change}
        self.took, self.at, self.seen = [], 0, 0

    shape, red = Tools.shape, Tools.red

    def start(self, name):
        self.name = name
        self.seen = len(h.checks)
        b.new_design()

    def trouble(self):
        """What went wrong on the way since the last time: a click that met something else, an error printed."""
        failed = [c for c in h.checks[self.seen:] if not c["ok"]]
        self.seen = len(h.checks)
        out = [["clicks", "%s: %s" % (c["name"], c["detail"])] for c in failed]
        fresh = h.new_errors()
        return out + ([["said", " | ".join(fresh)]] if fresh else [])

    def end(self):
        h.shot("%s-end" % self.name)

    # -- looking and clicking ------------------------------------------------------------------------
    def turn_to(self, steps, stop, P, normal=None):
        """The part turned so that this spot shows, everything in view -> True when there is such a way."""
        part = recipes.Part(steps, stop)
        far = np.linspace(0.4, 600.0, 1500)[:, None]
        here = np.array([P.x, P.y, P.z])
        for way in WAYS:
            way = np.array(way, float) / np.linalg.norm(way)
            if normal is not None and float(way @ np.array(normal, float)) < 0.3:
                continue
            if (part(here + way * far) > -0.05).any():
                continue
            h.view_still()
            look = V(*(-way))
            right = look.cross(V(0, 0, 1)).normalize()
            h.view().setCameraOrientation(App.Rotation(right, right.cross(look), look * -1, "ZXY"))
            e.fit()
            return True
        return False

    def lit(self, P, kind, off=0.25):
        """The pixel near this spot of the part where a face / an edge / a vertex that goes through it lights up."""
        h.uncover(P)
        first = h.screen_point(P)
        gl = h.gl_widget()
        ratio = gl.devicePixelRatioF()
        for dx, dy in sorted(((i, j) for i in range(-6, 7) for j in range(-6, 7)), key=lambda d: d[0] ** 2 + d[1] ** 2):
            pos = QtCore.QPoint(first.x() + dx, first.y() + dy)
            info = h.view().getObjectInfo((int(pos.x() * ratio), int((gl.height() - pos.y()) * ratio)))
            if not info or not str(info.get("Component", "")).startswith(kind) or h.covered(pos):
                continue
            element = App.ActiveDocument.getObject(info["Object"]).Shape.getElement(info["Component"])
            if element.distToShape(Part.Vertex(P))[0] < off:
                return pos
        # (the edge in an inside corner lights up under a pointer, but the program's own word on what is there is one of
        # the two faces: they are a hair nearer to the eye)
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0), (0, 2), (0, -2)):
            pos = QtCore.QPoint(first.x() + dx, first.y() + dy)
            h.move(pos)
            h.view_drawn()
            now = Gui.Selection.getPreselection()
            name = now.SubElementNames[0].split(".")[-1] if now and now.SubElementNames else ""
            if name.startswith(kind):
                element = now.Object.getSubObject(now.SubElementNames[0])
                if element.distToShape(Part.Vertex(P))[0] < off:
                    return pos
        return None

    def click_on(self, steps, stop, P, kind, normal=None):
        if not self.turn_to(steps, stop, P, normal):
            raise sums.CannotSay("%s at %s is hidden from everywhere" % (kind, tuple(P)))
        pos = self.lit(P, kind)
        if pos is None:
            h.check("a %s lights up at %s" % (kind, tuple(round(c, 3) for c in P)), False, h.click_context(h.screen_point(P)))
            raise Refused("nothing to click at %s" % (tuple(P),))
        x.click(pos)
        h.settle()

    def face_spots(self, steps, step, of, plane, w, sign):
        """A good spot of each piece of the level face of step `of`, where `step` starts: far from its outline, and near
        what will be drawn when there is room."""
        out = []
        for most, spots in recipes.level_face(steps, step, of, plane, w, sign):
            if most < 2:
                continue
            # (Hole shows X and Y of the click, and one of them may count the other way: on an axis nobody can tell)
            told = [spot for spot in spots if min(abs(spot[0]), abs(spot[1])) > 1.0 and spot[2] >= min(2, most)]
            u, v, _room = max(told or spots, key=lambda spot: spot[2])
            if step.get("shape"):
                box = recipes.flat_box(step["shape"])
                u, v, _room = min((spot for spot in spots if spot[2] >= min(4, most)),
                                  key=lambda spot: math.hypot(spot[0] - (box[0] + box[2]) / 2, spot[1] - (box[1] + box[3]) / 2))
            out.append(_vec(plane, u, v, w))
        if not out:
            raise sums.CannotSay("too little of the face to click")
        return out

    def on_face(self, steps, step):
        """(plane, height, sign, a spot of the face)."""
        plane, w, sign, spot = recipes.start_spot(steps, step)
        if spot is None:
            raise sums.CannotSay("no spot of the face is there")
        of = recipes.by_id(steps, step["on"]["step"])
        return plane, w, sign, self.face_spots(steps, step, of, plane, w, sign)[0]

    # -- dialogs -------------------------------------------------------------------------------------
    def type(self, row, text, number=1):
        e.value(row, text, number)
        self.typed[row, number] = text

    def ok(self):
        for (row, number), text in self.typed.items():
            field = e.row(row, number)
            shows = field.text() if field is not None and hasattr(field, "text") else ""
            value = re.match(r"-?[\d.]+", shows.replace(",", "."))
            same = value is not None and abs(float(value[0]) - float(text)) < 0.0051
            h.check("%s still shows what was typed" % row, same, (text, shows))
        self.typed = {}
        said = b.said()
        b.button("OK")
        try:
            h.wait_for(lambda: b.panel() is None or "⚠" in b.said() and not h.busy(), "the dialog to close after OK: %s" % said)
        except h.WaitTimeout:
            raise Refused("the dialog stays open: %s" % b.said())
        h.settle()
        if b.panel() is not None:
            raise Refused("the dialog says: %s" % b.said())

    def made(self, step, before):
        """The new steps of the timeline: the last is this one's, a sketch before it its sketch."""
        new = [t for t in b.titles() if t not in before]
        if not new:
            raise Refused("nothing new in the timeline: %s" % b.said())
        names = _names()
        self.titles[step["id"]] = names[new[-1]]
        for title in new[:-1]:
            if title.startswith("Sketch"):
                self.sketches[step["id"]] = names[title]

    def title(self, kept):
        """What the timeline calls a step now, None when it is gone. (It counts the steps of a kind: with "Rectangular
        Pattern 1" deleted the second one is called that, and the next Delete found nothing to do: 23/1000071.)"""
        names = _names()
        for title, name in names.items():
            if name == kept:
                return title
        title = self.called.get(kept)  # (Fission's own Fillet or Shell took its place: another step, called the same)
        known = set(self.titles.values()) | set(self.sketches.values())
        return title if title in names and names[title] not in known else None

    # -- sketches ------------------------------------------------------------------------------------
    def local(self, P):
        p = h.in_sketch().getGlobalPlacement().inverse().multVec(P)
        return float(p.x), float(p.y)

    def flat_of(self, plane, point):
        """(u, v) of a point of the open sketch."""
        P = h.in_sketch().getGlobalPlacement().multVec(V(point.x, point.y, 0))
        u, v, _w = sums.frame(plane, np.array([[P.x, P.y, P.z]]))
        return float(u[0]), float(v[0])

    def draw(self, plane, w, shape):
        """Draws the outline; the recipe's shape gets the place where it came to lie."""
        if h.in_sketch() is None:
            raise Refused("no sketch opened: %s" % b.said())
        h.view_still()

        def at(u, v):
            return self.local(_vec(plane, u, v, w))

        before = len(h.in_sketch().Geometry)
        low_u, low_v, high_u, high_v = recipes.flat_box(shape)
        e.zoom_out(at(low_u, low_v), at(high_u, high_v))
        u, v = shape["at"]
        if shape["kind"] == "circle":
            b.key("c")
            h.settle()
            b.at(*at(u, v))
            h.settle()
            b.type_text("%g\n" % shape["d"])
            h.settle()
            b.end_tool()
            made = [g for g in h.in_sketch().Geometry[before:] if hasattr(g, "Radius")]
            self._must(made, "a circle is drawn")
            shape["at"] = list(self.flat_of(plane, made[0].Center))
        elif shape["kind"] == "rect":
            e.menu("CREATE", "Center Rectangle")
            b.at(*at(u, v))
            h.settle()
            one, two = at(u, v), at(u + 1, v)
            wide, high = shape["size"] if abs(two[0] - one[0]) > 0.5 else shape["size"][::-1]
            b.type_text("%g\t%g\n" % (wide, high))
            h.settle()
            b.end_tool()
            lines = [g for g in h.in_sketch().Geometry[before:] if hasattr(g, "StartPoint")][:4]
            self._must(len(lines) == 4, "a rectangle is drawn")
            ends = [self.flat_of(plane, g.StartPoint) for g in lines] + [self.flat_of(plane, g.EndPoint) for g in lines]
            shape["at"] = [(min(p[i] for p in ends) + max(p[i] for p in ends)) / 2.0 for i in (0, 1)]
        elif shape["kind"] == "slot":
            half = shape["length"] / 2.0
            a, c = (half, 0.0) if shape.get("along", "u") == "u" else (0.0, half)
            e.menu("CREATE", "Center to Center Slot")
            b.at(*at(u - a, v - c))
            h.settle()
            b.at(*at(u + a, v + c))
            h.settle()
            b.type_text("%g\n" % shape["width"])
            h.settle()
            b.end_tool()
            arcs = [g for g in h.in_sketch().Geometry[before:] if hasattr(g, "Radius")]
            self._must(len(arcs) == 2, "a slot is drawn")
            one, two = (self.flat_of(plane, g.Center) for g in arcs)
            off = min(abs(one[0] - two[0]), abs(one[1] - two[1]))
            if 1e-6 <= off < 2.0:  # (one end snapped to a corner or the middle of an edge near by: some ten pixels)
                raise sums.CannotSay("the slot is not quite straight: one end of it snapped to the part")
            self._must(off < 1e-6, "the slot is straight")
            shape["at"] = [(one[0] + two[0]) / 2.0, (one[1] + two[1]) / 2.0]
            shape["length"] = math.dist(one, two)
        else:
            points = sums.outline(shape)
            b.key("l")
            h.settle()
            for p in points:
                b.at(*at(*p))
                h.settle()
            # (back to where the first point came to lie: it may have snapped to the grid)
            first = [g for g in h.in_sketch().Geometry[before:] if hasattr(g, "StartPoint")][0]
            b.at(*at(*self.flat_of(plane, first.StartPoint)))
            h.settle()
            b.end_tool()
            lines = [g for g in h.in_sketch().Geometry[before:] if hasattr(g, "StartPoint")]
            self._must(len(lines) == len(points), "%d lines are drawn" % len(points))
            ends = [self.flat_of(plane, p) for g in lines for p in (g.StartPoint, g.EndPoint)]
            shape["at"] = [0.0, 0.0]
            shape["corners"] = [list(min(ends, key=lambda q: math.dist(q, p))) for p in points]
        if self.tied(before):
            shape["tied"] = True
        if self.tied(before, axes=True):
            shape["held"] = True

    @staticmethod
    def tied(before, axes=False):
        """What was drawn since the sketch had `before` curves snapped to an edge of the part (or to an axis), and goes along
        with it: recipes.carries_along."""
        pairs = [pair for c in h.in_sketch().Constraints
                 for pair in ((c.First, c.Second), (c.First, c.Third), (c.Second, c.Third)) if min(pair) > -2000]
        return any((min(pair) < 0 if axes else min(pair) <= -3) and max(pair) >= before for pair in pairs)

    def _must(self, ok, words):
        if not ok:
            h.shot("not-drawn")
            raise Refused("not so: %s (%s; %s)" % (words, b.said(), [type(g).__name__ for g in h.in_sketch().Geometry]))

    def finish(self):
        b.finish()
        if h.in_sketch() is not None:
            raise Refused("the sketch stays open: %s" % b.said())

    def _outline(self, steps, step):
        """The sketch of an extrude, drawn and finished -> the way its arrow points along w (+1 / -1)."""
        if step.get("on"):
            plane, w, sign, P = self.on_face(steps, step)
            if not self.turn_to(steps, step["id"], P, self._normal(plane, sign)):
                raise sums.CannotSay("the face is hidden from everywhere")
            b.ribbon("Create Sketch")
            h.settle()
            pos = self.lit(P, "Face")
            self_ok = h.check("the face lights up", pos is not None, h.click_context(h.screen_point(P)))
            if not self_ok:
                raise Refused("no face to click")
            x.click(pos)
            h.settle()
        else:
            plane, w = step["plane"], 0.0
            if len(steps) > 1 and steps[0] is not step:
                from Fission180Tests.gui import plane_input as pl

                b.ribbon("Create Sketch")
                h.settle()
                pl.pick_in_browser(plane + "_Plane")
                h.settle()
            else:
                b.plane(plane)
        self.draw(plane, w, step["shape"])
        self.finish()
        return sign if step.get("on") else 1  # (as in Fusion: out of the face; along +X, +Y or +Z from an origin plane)

    @staticmethod
    def _normal(plane, sign):
        out = [0, 0, 0]
        out[sums.AXES[plane][2]] = sign
        return out

    # -- building ------------------------------------------------------------------------------------
    def step(self, steps, step):
        before = b.titles()
        getattr(self, "_" + step["do"])(steps, step)
        self.made(step, before)

    def _extrude(self, steps, step):
        up = self._outline(steps, step)
        b.key("e")
        h.settle()
        profiles = e.row("Profiles")
        if profiles is not None and not any(ch.isdigit() for ch in profiles.text()):
            u, v = step["shape"]["at"]
            low, high, start, _way = recipes.span(steps, step)
            x.click(h.screen_point(_vec(step["plane"], u, v, start)))
            h.settle()
            for u, v in recipes.other_areas(steps, step):
                had = _count(e.row("Profiles").text())
                for _ in range(2):  # (one area after all: the click let go of it, the next takes it again)
                    x.click(h.screen_point(_vec(step["plane"], u, v, start)))
                    h.settle()
                    if _count(e.row("Profiles").text()) >= had:
                        break
        if step.get("both"):
            e.choose("Direction", "Symmetric")
        if step["op"] == "cut":
            e.choose("Operation", "Cut")
        elif step["op"] == "join" and e.row("Operation").currentText() == "Cut":
            # (a boss that starts partly in another one: Cut is proposed, as in Fusion, and a person picks Join)
            e.choose("Operation", "Join")
        if step.get("taper"):
            self.type("Taper Angle", "%g" % step["taper"])
        way = recipes.span(steps, step)[3]
        self.sign[step["id"]] = 1 if step.get("both") else way * up
        if step.get("through"):
            e.choose("Extent Type", "All")
            if way != up:
                b.button("Flip")
                h.settle()
        else:
            self.type("Distance", "%g" % (step["distance"] * self.sign[step["id"]] / (2.0 if step.get("both") else 1.0)))
        self.ok()

    def _turn(self, steps, step):
        b.plane("XZ")
        self.draw("XZ", 0.0, step["shape"])
        self.finish()
        e.menu("CREATE", "Revolve")
        if not any(ch.isdigit() for ch in e.row("Axis").text()):
            self.axis("Z")
        self.ok()

    def axis(self, name):
        """The row of an origin axis in the browser."""
        tree = bodies_steps.browser()
        if tree.row(name) is None:
            shell_draft_steps.expand_browser_row("Origin")
        w_.click_item(tree, lambda: tree.row(name), tree.label_point, what="the %s row" % name)
        h.settle()

    def _hole(self, steps, step):
        plane, w, sign, P = self.on_face(steps, step)
        normal = self._normal(plane, sign)
        if len(step["at"]) > 1:
            if not self.turn_to(steps, step["id"], P, normal):
                raise sums.CannotSay("the face is hidden from everywhere")
            b.ribbon("Create Sketch")
            h.settle()
            x.click(self.lit(P, "Face") or h.screen_point(P))
            h.settle()
            if h.in_sketch() is None:
                raise Refused("no sketch opened: %s" % b.said())
            before = len(h.in_sketch().Geometry)
            box = recipes.flat_box(recipes.by_id(steps, step["on"]["step"])["shape"])
            e.zoom_out(*(self.local(_vec(plane, u, v, w)) for u, v in (box[:2], box[2:])))
            e.menu("CREATE", "Point")
            for u, v in step["at"]:
                b.at(*self.local(_vec(plane, u, v, w)))
                h.settle()
            b.end_tool()
            points = [g for g in h.in_sketch().Geometry[before:] if type(g).__name__ == "Point"]
            self._must(len(points) == len(step["at"]), "%d points are drawn" % len(step["at"]))
            step["at"] = [list(self.flat_of(plane, V(g.X, g.Y, 0))) for g in points]
            if self.tied(before):
                step["tied"] = True
            self.finish()
            self.turn_to(steps, step["id"], P, normal)
            b.key("h")
            h.settle()
            e.choose("Placement", "From Sketch (Multiple Holes)")
            for u, v in step["at"]:
                Q = _vec(plane, u, v, w)
                h.uncover(Q)
                x.click(self.lit(Q, "Vertex", 1e-3) or h.screen_point(Q))
                h.settle()
        else:
            if not self.turn_to(steps, step["id"], P, normal):
                raise sums.CannotSay("the face is hidden from everywhere")
            b.key("h")
            h.settle()
            pos = self.lit(P, "Face")
            if pos is None:
                raise Refused("no face lights up at %s: %s" % (tuple(P), h.click_context(h.screen_point(P))))
            x.click(pos)
            h.settle()
            (u, v), (a, c) = step["at"][0], sums.AXES[plane][:2]
            place = _vec(plane, u, v, w)
            shown = [float(e.row(k).text().split()[0]) for k in ("X", "Y")]
            # (X and Y are the design's own; on a face that looks along X they are Y and Z)
            axes = sorted((a, c))
            near = [P[i] for i in axes]
            # (and from below or behind one of them counts the other way: the face's own. A hole 0.16 mm off the middle does
            # not say which; how the face looks at you does)
            ahead = sign * (-1 if plane == "XZ" else 1)
            both = [(1, 1)] if ahead > 0 else [(1, -1), (-1, 1)]
            off = [sum(abs(shown[i] * ways[i] - near[i]) for i in (0, 1)) for ways in both]
            ways = both[off.index(min(off))]
            if len(both) > 1 and abs(off[0] - off[1]) < 0.05 and max(abs(place[i]) for i in axes) > 1e-6:
                raise sums.CannotSay("which of X and Y counts the other way, this near the middle")
            close = max(abs(shown[i] * ways[i] - near[i]) for i in (0, 1)) < 1.0
            h.check("X and Y say where the click was", close and max(ways) == 1, (shown, near))
            for name, axis, way in zip("XY", axes, ways):
                self.type(name, "%.6g" % (way * place[axis]))
        # (a hole starts with the settings of the last one, as in Fusion)
        e.choose("Hole Type", {"bore": "Counterbore", "sink": "Countersink"}.get(step.get("head"), "Simple"))
        e.choose("Extents", "All" if step.get("through") else "Distance")
        self.type("Diameter", "%g" % step["d"])
        if step.get("head") == "bore":
            self.type("Counterbore Diameter", "%g" % step["head_d"])
            self.type("Counterbore Depth", "%g" % step["head_deep"])
        if step.get("head") == "sink":
            self.type("Countersink Diameter", "%g" % step["head_d"])
            self.type("Countersink Angle", "%g" % step["head_angle"])
        if not step.get("through"):
            self.type("Depth", "%g" % step["depth"])
            tip = step.get("tip", 180) < 180
            e.choose("Drill Point", "Angle" if tip else "Flat")
            if tip:
                self.type("Tip Angle", "%g" % step["tip"])
        self.ok()

    def _corner(self, steps, step):
        b.key("escape")
        if step["kind"] == "round":
            b.key("f")
        else:
            e.menu("MODIFY", "Chamfer")
        h.settle()
        for _kind, spot in Tools.edges_of(self, steps, step):
            P = V(*spot)
            if self.chosen(P):
                continue  # (lit up with the one before: a chain of smooth edges)
            self.click_on(steps, step["id"], P, "Edge")
            if not self.chosen(P):
                h.check("the edge at %s is chosen" % (tuple(spot),), False, b.said())
        self.type("Radius" if step["kind"] == "round" else "Distance", "%g" % step["size"])
        self.ok()

    @staticmethod
    def chosen(P):
        """Is an edge or face through this spot lit up as chosen?"""
        for one in Gui.Selection.getSelectionEx():
            for element in one.SubObjects:
                if element.ShapeType == "Edge" and element.distToShape(Part.Vertex(P))[0] < 0.05:
                    return True
        return False

    def _shell(self, steps, step):
        base = steps[0]
        e.menu("MODIFY", "Shell")
        if not step["open"]:
            tree = bodies_steps.browser()
            row = next(o.Label for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body" and o.Tip is not None)
            if tree.row(row) is None:
                shell_draft_steps.expand_browser_row("Bodies")
            w_.click_item(tree, lambda: tree.row(row), tree.label_point, what="the body's row")
            h.settle()
        low, high, _s, _w = recipes.span(steps, base)
        for end in step["open"]:
            sign, w = (1, high) if end == "top" else (-1, low)
            if any(most < 2 for most, _spots in recipes.level_face(steps, step, base, base["plane"], w, sign)):
                raise sums.CannotSay("a sliver of the face is too narrow to click")
            for P in self.face_spots(steps, step, base, base["plane"], w, sign):
                had = _count(e.row("Faces/Body").text())
                self.click_on(steps, step["id"], P, "Face", self._normal(base["plane"], sign))
                if _count(e.row("Faces/Body").text()) < had:  # (one face after all: the click let go of it)
                    self.click_on(steps, step["id"], P, "Face", self._normal(base["plane"], sign))
        self.type("Inside Thickness", "%g" % step["thick"])
        self.ok()

    def _pick_steps(self, step):
        for name in step["of"]:
            b.step(self.title(self.titles[name]))
            h.settle()

    def _row(self, steps, step):
        e.menu("CREATE", "Rectangular Pattern")
        self._pick_steps(step)
        e.pick("Direction")
        ways = [step["by"]] + ([step["and"]] if step.get("and") else [])
        for (dx, dy), _n in ways:
            self.axis("X" if dx else "Y")
        for number, ((dx, dy), n) in enumerate(ways, 1):
            self.type("Quantity", "%d" % n, number)
            if number == 1:
                e.choose("Distance Type", "Spacing")
            self.type("Distance", "%g" % (dx or dy), number)
        self.ok()

    def _around(self, steps, step):
        e.menu("CREATE", "Circular Pattern")
        self._pick_steps(step)
        e.pick("Axis")
        self.axis("Z")
        self.type("Quantity", "%d" % step["n"])
        self.ok()

    def _mirror(self, steps, step):
        from Fission180Tests.gui import plane_input as pl

        e.menu("CREATE", "Mirror")
        self._pick_steps(step)
        e.pick("Mirror Plane")
        pl.pick_in_browser(step["over"] + "_Plane")
        h.settle()
        self.ok()

    # -- changes -------------------------------------------------------------------------------------
    ROWS = {"distance": ("Distance", 1), "taper": ("Taper Angle", 1), "d": ("Diameter", 1), "depth": ("Depth", 1),
            "head_deep": ("Counterbore Depth", 1), "head_angle": ("Countersink Angle", 1), "thick": ("Inside Thickness", 1),
            "n": ("Quantity", 1), "by.1": ("Quantity", 1), "by.0.0": ("Distance", 1), "by.0.1": ("Distance", 1),
            "and.1": ("Quantity", 2), "and.0.0": ("Distance", 2), "and.0.1": ("Distance", 2)}

    def change(self, steps, edit):
        if "undo" in edit or "redo" in edit:
            self.at += edit.get("redo", 0) - edit.get("undo", 0)
            want, press = self.took[self.at], b.undo if "undo" in edit else b.redo
            for _ in range(60):  # (until the change is gone or back, as a person does: some take more than one)
                now = App.ActiveDocument.UndoCount
                if now == want:
                    return
                press(1)
                if App.ActiveDocument.UndoCount == now:
                    break
            raise Refused("%s: %d steps to undo, wanted %d" % (edit, App.ActiveDocument.UndoCount, want))
        b.close_tool()
        self.called.update({name: title for title, name in _names().items()})
        if not self.took:
            self.took = [App.ActiveDocument.UndoCount]
        self._change(steps, edit)
        h.settle()
        now = App.ActiveDocument.UndoCount
        if "reopen" in edit:
            self.took, self.at = [now], 0
        else:
            self.took, self.at = self.took[: self.at + 1] + [now], self.at + 1

    def _change(self, steps, edit):
        if "set" in edit:
            step = recipes.by_id(steps, edit["set"])
            sketch = {f: n for f, n in edit["to"].items() if f.startswith("shape.")}
            dialog = {f: n for f, n in edit["to"].items() if not f.startswith("shape.")}
            if sketch:
                e.edit(self.title(self.sketches[step["id"]]))
                for field, number in sketch.items():
                    self.resize(step, field, number)
                self.finish()
            if dialog:
                e.edit(self.title(self.titles[step["id"]]))
                for field, number in dialog.items():
                    row, which = self.ROWS.get(field, (None, 1))
                    if field == "size":
                        row = "Radius" if step["kind"] == "round" else "Distance"
                    if field == "head_d":
                        row = "Counterbore Diameter" if step["head"] == "bore" else "Countersink Diameter"
                    if field == "distance":
                        number = number * self.sign[step["id"]]
                    self.type(row, "%g" % number, which)
                self.ok()
        elif "off" in edit:
            self.menu(self.title(self.titles[edit["off"]]), "Suppress Features")
        elif "on" in edit:
            for step in steps:
                if step["id"] in recipes.needs(steps, edit["on"]):
                    title = self.title(self.titles[step["id"]])
                    if "Unsuppress Features" in [t for t, _on in ti.menu_entries(title)]:
                        self.menu(title, "Unsuppress Features")
        elif "delete" in edit:
            names = [s["id"] for s in steps if s["id"] in recipes.needs(steps, edit["delete"])]
            for name in names[::-1]:
                title = self.title(self.titles[name])  # (a pattern goes with what it repeats)
                if title is not None:
                    self.menu(title, "Delete")
        elif "reopen" in edit:
            e.save_close_open(self.name) if not App.ActiveDocument.FileName else self.again()

    def again(self):
        """Saved once already: Ctrl+S, the tab closed, opened from Home."""
        name = App.ActiveDocument.Label
        b.key("s", "ctrl")
        h.settle()
        if b.dialog() is not None:  # (from the second save on, it asks what changed in this version)
            b.key("enter")
            h.wait_for(lambda: b.dialog() is None, "the Save window to close")
            h.settle()
        b.close_front()
        b.open_from_home(name)

    def menu(self, title, entry):
        ti.menu(title, entry)
        h.settle()
        asks = b.dialog()
        if asks is not None:  # (a question about what hangs on it: yes)
            h.check("a question after %s: %s" % (entry, b.buttons()), True)
            b.key("enter")
            h.settle()

    def resize(self, step, field, number):
        """A double click on the dimension, the new size typed."""
        kinds = {"shape.size.0": "DistanceX", "shape.size.1": "DistanceY"}
        old = step["shape"]
        for key in field.split(".")[1:]:
            old = old[int(key) if isinstance(old, list) else key]
        sk = h.in_sketch()
        found = [i for i, value in b.sizes().items() if abs(value - old) < 1e-6]
        if len(found) > 1:
            found = [i for i in found if self._runs(sk, i) == kinds.get(field)] or found
        self._must(found, "a dimension of %g is there: %s" % (old, b.sizes()))
        label = si.dimension_label(sk, found[0])
        b.bring_out(label)
        x.double_click(h.screen_point(label))
        h.settle()
        b.type_text("%g\n" % number)
        h.settle()

    @staticmethod
    def _runs(sk, index):
        """DistanceX or DistanceY: the way the line of a length runs."""
        c = sk.Constraints[index]
        if c.Type != "Distance":
            return c.Type
        g = sk.Geometry[c.First]
        way = g.EndPoint - g.StartPoint
        return "DistanceX" if abs(way.x) > abs(way.y) else "DistanceY"


def first_start():
    """Once per window: an empty folder of designs."""
    b.start("night")
    assert taskui is not None and os.path.isdir(b.s["folder"])
