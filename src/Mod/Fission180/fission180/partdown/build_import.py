# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a part takes in from outside, as steps in Fission: another part of the design, or a STEP file (no Qt).

The first line of a part that is a STEP file is Fission's own Insert STEP step. Everything else is taken from a hidden
body with Combine and Keep Tools: another part as it is, a STEP file as a body of its own (design_files.py), one that is
moved or resized first as a copy that follows it."""

import FreeCAD as App

from . import build_wrap, faces, sketches, values
from .making import Cannot, mark, turned_to
from ..i18n import tfmt, tr

LEFT_OUT = {
    "stitch": tr("Fission joins the surfaces of a file by itself when it opens one, not by a distance that is given."),
    "thick": tr("making a solid of open surfaces is not converted yet."),
    "side": tr("making a solid of open surfaces is not converted yet."),
    "simplify": tr("it is only for triangle meshes, which cannot be converted yet."),
    "unit": tr("it is only for triangle meshes, which cannot be converted yet."),
}


def place_of(told):
    """(point, z, x) of an origin:, z and x None when it only moves."""
    origin = told.get("origin")
    if isinstance(origin, dict):
        place = origin.get("place")
        if place is None or place.get("spin"):
            raise Cannot(tr("this origin is not a point and not one place."))
        if place.get("x") is None:
            raise Cannot(tr("the file does not say which way of the import becomes the X of the part: add x: to the place."))
        return place["origin"], place["z"], place["x"]
    return origin, None, None


def is_moved(told):
    return told.get("origin") is not None or told.get("scale") is not None


def put(body, told, names, name):
    """Moves, turns and resizes what is in `body`, as `told` says: [(step, what it does, in words)]. Its own coordinates
    count, wherever the body stands."""
    from .. import move, scale

    made = []

    def moved(suffix, words, **options):
        options.update(bodies=[body], move_type="free", own_frames=True, pivot=App.Vector(0, 0, 0))
        made.append((move.build(options, name=name)[0], suffix, words))
        body.Document.recompute([body])

    point, z, x = place_of(told)
    if any(values.number(c) or values.formula(c) for c in point or ()):
        away = {"d" + axis: sketches.minus(c) for axis, c in zip("xyz", point)}
        texts = {key: names.text(c, "mm") for key, c in away.items()}
        moved(".moved", "moved", expressions={k: v for k, v in texts.items() if v}, **{k: values.number(c) for k, c in away.items()})
    if z is not None:
        if any(values.formula(c) for c in list(z) + list(x)):
            raise Cannot(tr("an import that is turned by a param is not converted yet."))
        z, x = (App.Vector(*(values.number(c) for c in way)) for way in (z, x))
        turn = turned_to(z, x).inverted()
        if turn.Angle > 1e-9:
            rz, ry, rx = turn.toEuler()
            moved(".turned", "turned", rx=rx, ry=ry, rz=rz)
    by = told.get("scale")
    if by is not None:
        texts = [names.text(c, "") or "" for c in (by if isinstance(by, list) else [by])]
        if isinstance(by, list):
            options, texts = {"uniform": False, "factors": [values.number(c) for c in by]}, dict(zip("xyz", texts))
        else:
            options, texts = {"uniform": True, "factor": values.number(by)}, {"factor": texts[0]}
        if any(texts.values()) or any(f != 1.0 for f in scale.factors_of(options)):
            made.append((scale.make(body, body.Tip, None, options, name, texts), ".scaled", "resized"))
            body.Document.recompute([body])
    return made


class Imports(build_wrap.Wraps):
    @staticmethod
    def _taken(step):
        """What the line takes in, with its options: {"part" or "step", "origin", "scale", ...}."""
        told = dict(step["import"]) if "import" in step else {"part": step.get("part")}
        if step.get("gap") is not None:
            told["gap"] = step["gap"]
        for word, why in LEFT_OUT.items():
            if told.get(word) is not None:
                raise Cannot(tfmt("{option}: {reason}", option=word, reason=why))
        return told

    def _source(self, told):
        """The hidden body, or the other part, that a line joins or cuts with: moved and resized, and then its gap."""
        if told.get("step"):
            body = self.files(told)
        else:
            for word in ("solid", "named"):
                if told.get(word) is not None:
                    raise Cannot(tr("{option}: is for a STEP file, and {part} is drawn here.", option=word, part=told["part"]))
            body = self.sources(told["part"]) if self.sources else None
        if body is None:
            raise Cannot(tr("{part}, which it takes in, could not be built.", part=told["part"]))
        if is_moved(told):
            body = self.placed(body, told, self.names)
        gap = told.get("gap")
        return self.larger(body, gap, self.names) if gap and values.number(gap) else body

    def _import(self, step):
        """Another part's solid, or that of a STEP file, in this one."""
        from .. import bodies, combine

        told = self._taken(step)
        if self.shape() is not None:
            return combine.build({"target": self.body, "tools": [self._source(told)], "operation": "join",
                                  "keep_tools": True, "own_frames": True}, name=step["id"])  # fmt: skip
        if told.get("gap") and values.number(told["gap"]):  # (the gap comes last, and Fission moves faces of a body only)
            return self._copy_into(self._source(told), self.body, step["id"])
        try:
            if told.get("step"):
                first = self.files(told, self.body)
            else:
                first = self._copy_into(self._source(dict(told, origin=None, scale=None)), self.body, step["id"])
                self.doc.recompute([self.body])
            rows = [(first, ".taken", "as it comes")] + put(self.body, told, self.names, step["id"])  # no-tr
        except Exception:  # (one of several steps failed: none of them stays)
            from . import design_files

            base = self.body.BaseFeature
            for obj in reversed([o for o in self.body.Group if o.isDerivedFrom("PartDesign::Feature")]):
                bodies.remove_step(obj)
            design_files.base_out(self.doc, self.body, base)
            raise
        for obj, suffix, words in rows[:-1]:
            obj.Label = "%s (%s)" % (step["title"], words)
            mark(obj, step["key"] + suffix)
        return rows[-1][0]

    def _copy_into(self, source, body, name):
        """A copy that follows (Move/Copy with Create Copy) as the first step of a body."""
        from .. import move

        return move.build({"bodies": [source], "move_type": "free", "copy": True, "into": body}, name=name)[0]

    def _cut_import(self, step):
        from .. import combine

        source = self._source(self._taken(step))
        feature = combine.build({"target": self.body, "tools": [source], "operation":
                                 "intersect" if step.get("outside") else "cut", "keep_tools": True,
                                 "own_frames": True},
                                name=step["id"])  # fmt: skip
        self.traces[step["id"]] = faces.Trace({"walls": source.Shape.Faces})
        return feature
