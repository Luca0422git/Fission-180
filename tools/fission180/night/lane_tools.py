# SPDX-License-Identifier: LGPL-2.1-or-later
"""A recipe through Fission 180's tools without a window: the same code as the dialogs' (README.md).

Runs inside FreeCAD's command line. The Lane makes a design step by step and changes it; run() asks it for the shape
at every stage. Picks are said by a place ("the edge nearest to this point"), worked out from the recipe: never by a
number or a name, which is what a person's click is too."""

import math
import os
import re

import FreeCAD as App
import numpy as np

import recipe as recipes
import sums
from fission180.ai import headless


class Refused(Exception):
    """A tool said no (its words)."""


def _point(plane, u, v, w):
    return [round(float(c), 6) for c in sums.world(plane, np.array([u]), np.array([v]), np.array([w]))[0]]


def _normal(plane, sign):
    out = [0, 0, 0]
    out[sums.AXES[plane][2]] = sign
    return out


class Lane:
    can_window = False

    def __init__(self, folder):
        self.host = headless.HeadlessHost(allow_overwrite=True)
        self.folder, self.ids, self.sketches, self.name = folder, {}, {}, None
        self.took, self.at, self.said = [], 0, ""

    # -- the tools ---------------------------------------------------------------------------------
    def call(self, name, /, **args):
        answer = headless.call(name, args, self.host)
        if answer["is_error"]:
            raise Refused("%s: %s" % (name, " ".join(answer["text"].split())))
        return answer["text"]

    def made(self, name, /, **args):
        text = self.call(name, **args)
        found = re.search(r"Its id is '([^']+)'", text)
        if not found:
            raise Refused("%s gave no id: %s" % (name, text[:200]))
        self.said = text
        return found.group(1)

    def shape(self):
        doc = App.ActiveDocument
        bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Tip is not None]
        return bodies[0].Shape if bodies else None

    def trouble(self):
        return []

    def red(self):
        """Steps in error."""
        doc = App.ActiveDocument
        return [o.Label for o in doc.Objects if o.State and any(s in ("Error", "Invalid") for s in o.State)]

    # -- building ----------------------------------------------------------------------------------
    def start(self, name):
        self.name = name
        self.call("new_design", name=name)

    def geometry(self, shape, name):
        x, y = shape["at"]
        if shape["kind"] == "rect":
            return {"center_rect": [x, y] + list(shape["size"]), "name": name}
        if shape["kind"] == "circle":
            return {"circle": [x, y, shape["d"] / 2.0], "name": name}
        if shape["kind"] == "slot":
            half = shape["length"] / 2.0
            a, b = (half, 0.0) if shape.get("along", "u") == "u" else (0.0, half)
            return {"slot": [x - a, y - b, x + a, y + b, shape["width"]], "name": name}
        return {"polyline": [[a, b] for a, b in sums.outline(shape)], "name": name}

    def face_at(self, steps, step):
        """(plane, height, the level face a step starts on by a spot that is really there, that spot)."""
        plane, w, sign, spot = recipes.start_spot(steps, step)
        if spot is None:
            raise sums.CannotSay("no spot of the face is there")
        return plane, w, {
            "type": "plane", "normal": _normal(plane, sign), "near": _point(plane, *spot, w), "count": 1,
            "at": {"axis": "xyz"[sums.AXES[plane][2]], "value": round(float(w), 6)},
        }, spot

    def step(self, steps, step):
        getattr(self, "_" + step["do"])(steps, step)

    def _extrude(self, steps, step):
        name = step["id"]
        shape = step["shape"]
        if step.get("on"):
            plane, w, face, _spot = self.face_at(steps, step)
            place = {"plane": plane, "offset": w, "face": face}
        else:
            place = {"plane": step["plane"], "offset": step.get("offset", 0.0)}
        self.sketches[name] = self.made("create_sketch", geometry=[self.geometry(shape, name)], name=name, **place)
        goes = re.search(r"an extrude goes ([+-])", self.said)  # (what the arrow shows a person)
        args = {"profile": self.sketches[name], "operation": {"base": "new_body"}.get(step["op"], step["op"])}
        if step["op"] == "base":
            args["operation"] = "join"
        if step.get("taper"):
            args["taper"] = step["taper"]
        if step.get("both"):
            args["direction"] = "symmetric"
        elif step.get("on"):
            way = recipes.span(steps, step)[3]
            if way != (1 if goes is None or goes.group(1) == "+" else -1):
                args["flip"] = True
        if step.get("through"):
            args["through_all"] = True
        else:
            args["distance"] = step["distance"]
        self.ids[name] = self.made("extrude", **args)

    def _hole(self, steps, step):
        args = {"diameter": step["d"]}
        plane, w, face, spot = self.face_at(steps, step)
        if len(step["at"]) == 1 and not step.get("sketched") and spot == tuple(step["at"][0]):
            args.update(face=face, at=_point(plane, step["at"][0][0], step["at"][0][1], w))
        else:
            self.sketches[step["id"]] = self.made(
                "create_sketch", plane=plane, offset=w, face=face, name=step["id"],
                geometry=[{"circle": [u, v, 0.5], "name": "%s%d" % (step["id"], i)} for i, (u, v) in enumerate(step["at"])])
            args["sketch"] = self.sketches[step["id"]]
        if step.get("through"):
            args.update(extent="all")
        else:
            args.update(depth=step["depth"])
            if step.get("tip", 180) < 180:
                args.update(drill_point="angle", drill_angle=step["tip"])
        if step.get("head") == "bore":
            args.update(hole_type="counterbore", cbore_diameter=step["head_d"], cbore_depth=step["head_deep"])
        if step.get("head") == "sink":
            args.update(hole_type="countersink", csink_diameter=step["head_d"], csink_angle=step["head_angle"])
        self.ids[step["id"]] = self.made("hole", **args)

    def _turn(self, steps, step):
        name = step["id"]
        self.sketches[name] = self.made(
            "create_sketch", plane="XZ", geometry=[self.geometry(step["shape"], name)], name=name, dimensions="origin")
        self.ids[name] = self.made("revolve", profile=self.sketches[name], axis="Z", operation="join")

    def edges_of(self, steps, step):
        """One spot on each edge of a corner step, with the kind of edge."""
        of = recipes.by_id(steps, step["of"])
        if step["what"] == "upright":
            points = sums.outline(of["shape"])
            low, high, _s, _w = recipes.span(steps, of)
            return [("line", _point(of["plane"], *points[k], (low + high) / 2)) for k in step["corners"]]
        P, _na, _nb = recipes._rim(steps, step)
        round_one = step["what"] == "mouth" or of["shape"]["kind"] == "circle"
        if round_one:
            return [("circle", [float(c) for c in P[7]])]
        spots = [("line", [float(c) for c in p]) for p in (P[side: side + recipes.SIDE].mean(axis=0) for side in range(0, len(P), recipes.SIDE))]
        points = sums.outline(of["shape"])
        plane = of["plane"]
        w = float(sums.frame(plane, P[:1])[2][0])
        for corner in steps:  # (its rounded corners belong to the rim)
            if corner["id"] == step["id"]:
                break
            if corner["do"] == "corner" and corner["of"] == of["id"] and corner["what"] == "upright" and recipes._on(corner):
                for k in corner["corners"]:
                    here, before, after = points[k], points[k - 1], points[(k + 1) % len(points)]
                    one, two = sums._unit(here, before), sums._unit(here, after)
                    if corner["kind"] == "bevel":
                        s = corner["size"] / 2.0
                        spot = (here[0] + (one[0] + two[0]) * s, here[1] + (one[1] + two[1]) * s)
                        spots.append(("line", _point(plane, *spot, w)))
                        continue
                    half = math.acos(one[0] * two[0] + one[1] * two[1]) / 2.0
                    way = sums._unit((0, 0), (one[0] + two[0], one[1] + two[1]))
                    deep = corner["size"] / math.sin(half) - corner["size"]
                    spots.append(("circle", _point(plane, here[0] + way[0] * deep, here[1] + way[1] * deep, w)))
        return spots

    def _corner(self, steps, step):
        picks = [{"type": kind, "near": spot, "count": 1} for kind, spot in self.edges_of(steps, step)]
        edges = picks[0] if len(picks) == 1 else {"any_of": picks, "count": len(picks)}
        if step["kind"] == "round":
            self.ids[step["id"]] = self.made("fillet", edges=edges, radius=step["size"])
        else:
            self.ids[step["id"]] = self.made("chamfer", edges=edges, distance=step["size"])

    def _shell(self, steps, step):
        base = steps[0]
        low, high, _s, _w = recipes.span(steps, base)
        plane = base["plane"]
        axis = "xyz"[sums.AXES[plane][2]]
        if not step["open"]:
            self.ids[step["id"]] = self.made("shell", body=True, thickness=step["thick"])
            return
        faces = [{"type": "plane", "normal": _normal(plane, 1 if end == "top" else -1),
                  "at": {"axis": axis, "value": high if end == "top" else low}} for end in step["open"]]
        self.ids[step["id"]] = self.made(
            "shell", faces=faces[0] if len(faces) == 1 else {"any_of": faces}, thickness=step["thick"])

    def _row(self, steps, step):
        def way(by):
            (dx, dy), n = by
            return ("X", dx, n) if dx else ("Y", dy, n)

        axis, gap, n = way(step["by"])
        args = {"direction": axis, "quantity": n, "distance": gap, "distribution": "spacing"}
        if step.get("and"):
            axis, gap, n = way(step["and"])
            args.update(direction2=axis, quantity2=n, distance2=gap)
        self.ids[step["id"]] = self.made("rectangular_pattern", features=[self.ids[i] for i in step["of"]], **args)

    def _around(self, steps, step):
        self.ids[step["id"]] = self.made(
            "circular_pattern", features=[self.ids[i] for i in step["of"]], axis="Z", quantity=step["n"])

    def _mirror(self, steps, step):
        self.ids[step["id"]] = self.made("mirror", features=[self.ids[i] for i in step["of"]], plane=step["over"])

    # -- changes -----------------------------------------------------------------------------------
    FIELDS = {
        "extrude": {"distance": "distance", "taper": "taper"},
        "hole": {"d": "diameter", "depth": "depth", "head_d": None, "head_deep": "cbore_depth", "head_angle": "csink_angle"},
        "corner": {"size": None},
        "shell": {"thick": "thickness"},
        "around": {"n": "quantity"},
        "row": {"by.1": "quantity", "by.0.0": "distance", "by.0.1": "distance", "and.1": "quantity2",
                "and.0.0": "distance2", "and.0.1": "distance2"},
    }
    SKETCH = {"shape.size.0": "width", "shape.size.1": "height", "shape.d": "diameter", "shape.at.0": "x", "shape.at.1": "y",
              "shape.width": "width", "shape.length": "length"}

    def change(self, steps, edit):
        """steps: as they stood before the edit. An edit may take more than one step to undo (a size of the sketch and
        one of the dialog): each is remembered with how many it took."""
        if "undo" in edit or "redo" in edit:
            for _ in range(edit.get("undo", 0)):
                for _once in range(self.took[self.at - 1]):
                    self.call("undo")
                self.at -= 1
            for _ in range(edit.get("redo", 0)):
                for _once in range(self.took[self.at]):
                    self.call("redo")
                self.at += 1
            return
        calls = self._change(steps, edit)
        if "reopen" in edit:
            self.took, self.at = [], 0
        else:
            self.took, self.at = self.took[: self.at] + [calls], self.at + 1

    def _set(self, name, options):
        try:
            self.call("edit_step", step=name, set=options)
        except Refused as why:
            label = next((one for one in ("Set 1 Size", "Set 1 Distance") if one in str(why)), None)
            if label is None or len(options) != 1:
                raise
            # (a round or bevel that Fission made itself, where FreeCAD's cannot: its size goes another way)
            self.call("set_model_parameter", step=name, label=label, value=list(options.values())[0])

    def _change(self, steps, edit):
        if "set" in edit:
            step = recipes.by_id(steps, edit["set"])
            sizes, options = [], {}
            for field, number in edit["to"].items():
                if field in self.SKETCH:
                    sizes.append({"constraint": "%s.%s" % (step["id"], self.SKETCH[field]), "value": number})
                    continue
                option = self.FIELDS[step["do"]][field]
                if field == "size":
                    option = "radius" if step["kind"] == "round" else "distance"
                if field == "head_d":
                    option = "cbore_diameter" if step["head"] == "bore" else "csink_diameter"
                options[option] = number
            if sizes:
                self.call("set_sketch_dimension", sketch=self.sketches[step["id"]], set=sizes)
            if options:
                self._set(self.ids[step["id"]], options)
            return bool(sizes) + bool(options)
        elif "off" in edit:
            self.call("suppress_step", steps=[self.ids[edit["off"]]])
        elif "on" in edit:
            names = [i for i in (s["id"] for s in steps) if i in recipes.needs(steps, edit["on"])]
            self.call("suppress_step", steps=[self.ids[i] for i in names], suppress=False)
        elif "delete" in edit:
            names = [i for i in (s["id"] for s in steps) if i in recipes.needs(steps, edit["delete"])]
            self.call("delete_step", steps=[self.ids[i] for i in names])
        elif "reopen" in edit:
            path = os.path.join(self.folder, "%s.FCStd" % self.name)
            self.call("save_as", path=path, overwrite=True)
            self.call("close_design")
            self.call("open_design", path=path)
        return 1

    def end(self):
        for name in list(App.listDocuments()):
            App.closeDocument(name)
