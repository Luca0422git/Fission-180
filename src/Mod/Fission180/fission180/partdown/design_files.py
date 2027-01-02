# SPDX-License-Identifier: LGPL-2.1-or-later
"""STEP files that the lines of a Partdown design name, as bodies in Fission (no Qt).

Each is Fission's own Insert STEP step: at the beginning of the part that is made of it, or as a hidden body among the
construction shapes, once for each file and choice of a solid. The step remembers which version of the file it has, so
that an update can put a new one in its place."""

import json
import re
import typing

from . import build, build_import, finished, values
from ..i18n import tr, trn

FROM = "Fission180PartdownFile"  # on the object that holds a file's shape: [the file, its stamp, solid, named]
HOLDS = "#file"  # behind the name of a file: the hidden body with its shape
PLACED = "#placed"  # behind the mark of a body: a copy of it, moved and resized
HIDDEN = ("#larger", HOLDS, PLACED)  # what the marks of the bodies among the construction shapes end with
HOW = "Fission180PartdownPlaced"  # on that copy: where to


class Solid(typing.NamedTuple):
    """One solid of a STEP file, where the file has it. place: of its part in the file."""

    shape: object
    name: str
    part: str
    place: object
    colors: list


def load(row):
    """Reads a STEP file that came along: row["solids"], in the file's order, and row["tree"] (step_parts.tree()). The row
    keeps them, so that a file is read once in an import, and before its undo step begins (reading it opens a document
    of its own for a moment). Returns why it cannot be used, or None."""
    from .. import exchange_core, step_import, step_names

    if "solids" in row or "broken" in row:
        return row.get("broken")
    try:
        with finished.on_disk(row) as path:
            nodes = step_import.read_tree(path)
            with open(path, "rb") as opened:
                titles = set(step_names.product_names(opened.read()))
    except (exchange_core.ExchangeError, finished.NotFound, OSError) as exc:
        row["broken"] = tr("{file} could not be used: {reason}", file=row["name"], reason=str(exc).rstrip(".") + ".")
        return row["broken"]
    row["solids"], row["tree"], first = [], [], {}
    for one in finished._all(nodes):
        solids = [piece for piece in one["pieces"] if piece[0].Solids]
        place = [float(v) for line in rows(one["place"]) for v in line]
        if one["pieces"]:
            begin, title = first.setdefault(one["key"], (len(row["solids"]), _title(one["name"], titles)))
        for k, piece in enumerate(solids):
            colors = {tuple(round(c, 3) for c in color) for color in piece[1]}
            row["tree"].append({"title": title, "solid": begin + k, "stands": place, "color": _hex(colors)})
        if one["pieces"] and not solids:
            row["tree"].append({"title": title, "solid": None, "stands": place, "color": None})
        row["solids"] += [Solid(piece[0], piece[3], one["name"], one["place"], piece[1]) for piece in solids]
    return None


def _title(name, titles):
    """The name of a part, without the number that a program gives to a copy of it ("Pin:2", "Pin001")."""
    plain = re.sub(r"(?:%s)$" % finished.COPY.pattern, "", name)
    return plain if name not in titles and plain in titles else name


def rows(place):
    """The matrix of a FreeCAD placement as three rows (placing.py)."""
    m = place.toMatrix()
    return ((m.A11, m.A12, m.A13, m.A14), (m.A21, m.A22, m.A23, m.A24), (m.A31, m.A32, m.A33, m.A34))


def _hex(colors):
    """The one color that a solid has all over, or None."""
    return "#%02x%02x%02x" % tuple(round(c * 255) for c in next(iter(colors))) if len(colors) == 1 else None


def pick(found, name, solid=None, named=None):
    """The one shape that a line asks for, of the solids of a file."""
    if not found:
        raise build.Cannot(tr("{file} has no solid in it, only surfaces.", file=name))
    if named is not None:
        mine = [row for row in found if row.name == named] or [row for row in found if row.part == named]
        if not mine:
            known = sorted({row.name or row.part for row in found} - {""})
            raise build.Cannot(tr('{file} has no solid "{name}". Its solids: {solids}.', file=name, name=named, solids=", ".join(known[:12]) or tr("without names")))
        first = mine[0].shape
        if any(not row.shape.isPartner(first) and not _alike(row.shape, first) for row in mine[1:]):
            raise build.Cannot(trn(
                '{file} has {n} solid named "{name}": take one by its number, with solid:.',
                '{file} has {n} different solids named "{name}": take one by its number, with solid:.',
                len(mine),
                file=name,
                name=named,
            ))
        return first
    if solid is not None:
        which = int(values.number(solid))
        if not 0 <= which < len(found):
            raise build.Cannot(trn(
                "{file} has {n} solid, so there is no solid {number} (the first one is 0).",
                "{file} has {n} solids, so there is no solid {number} (the first one is 0).",
                len(found), file=name, number=which,
            ))
        return found[which].shape
    shapes = [row.shape for row in found]
    return shapes[0] if len(shapes) == 1 else shapes[0].multiFuse(shapes[1:])


def _alike(a, b):
    """The same solid in another place."""
    return len(a.Faces) == len(b.Faces) and abs(a.Volume - b.Volume) < 1e-6 * max(a.Volume, b.Volume)


class Files:
    """What design.Design does with them. self.steps: {name: the row of files.read()}."""

    def _tag(self, told):
        """What tells a shape from others; "own": a solid in the axes of its own part, not in those of the file."""
        solid = told.get("solid")
        out = [told["step"], told.get("stamp") or "", None if solid is None else int(values.number(solid)), told.get("named")]
        return out + ["own"] if told.get("own") else out

    def _file_shape(self, told):
        """The shape a line asks for: of the file, or of a step that has it already."""
        from .. import bodies

        tag = self._tag(told)
        key = json.dumps(tag)
        if key not in self.file_shapes:
            here = next((o for o in self.doc.Objects if getattr(o, FROM, "") == key), None)
            if here is not None:
                self.file_shapes[key] = here.Shape.copy()
            else:
                found = self._solids_of(told["step"])
                shape = bodies.baked(pick(found, told["step"], told.get("solid"), told.get("named")))
                if told.get("own"):
                    shape.transformShape(found[tag[2]].place.inverse().toMatrix(), True)
                self.file_shapes[key] = shape
        return self.file_shapes[key].copy()

    def _shape_kept(self, body):
        """What a body has of a STEP file, before it is made again: the file need not come along for that. Returns what
        its first step stands on."""
        base = body.BaseFeature
        if base is not None and getattr(base, FROM, ""):
            self.file_shapes[getattr(base, FROM)] = base.Shape.copy()
        return base

    def _solids_of(self, name):
        row = self.steps.get(name)
        if row is None or "path" not in row and "solids" not in row:
            raise build.Cannot(tr("{file} is needed again and did not come along this time: bring it in together with that STEP file.", file=name))
        why = load(row)
        if why:
            raise build.Cannot(why)
        return row["solids"]

    def _from_file(self, told, into=None):
        """The solid of a STEP file as a hidden body, once for each choice; or as the first step of the body `into`, which
        it returns."""
        from .. import bodies, components, step_import

        shape, tag = self._file_shape(told), json.dumps(self._tag(told))
        name = told["step"].rsplit("/", 1)[-1]
        body = into
        if into is None:
            mark = told["step"] + HOLDS
            for body in [o for key, o in self.ours() if key == mark]:
                base = body.BaseFeature
                had = json.loads(getattr(base, FROM, "[]") or "[]") if base is not None else []
                if had[2:] == self._tag(told)[2:]:
                    if had[1] != self._tag(told)[1]:  # (another version of the file: what stands on it follows)
                        base.Shape = shape
                        setattr(base, FROM, tag)
                        self.doc.recompute([body])
                    return body
            what = told.get("named") or ("solid %d" % self._tag(told)[2] if told.get("solid") is not None else "")  # no-tr
            body = components.new_body_in(self.doc, self._tool_home(), "%s of %s" % (what, name) if what else name)  # no-tr
            build.mark(body, mark)
        base = step_import.base_of(self.doc, components.component_of(body), body, shape)
        note(base, FROM, tag)
        self.doc.recompute([body])
        step_import.mark_step(body.Tip, name)
        if into is None:
            bodies.set_shown(body, False)
            return body
        return body.Tip

    def _placed(self, source, told, names):
        """A hidden copy of a body that follows it, moved and resized as a line says; one for all lines that say the same."""
        from .. import bodies, components, move

        how = json.dumps([_said(told.get(word), names) for word in ("origin", "scale")])
        mark = getattr(source, build.KEY, "") + PLACED
        for known in (o for key, o in self.ours() if key == mark):
            if getattr(known, HOW, "") == how:
                return known
        body = components.new_body_in(self.doc, self._tool_home(), "%s, moved" % source.Label)  # no-tr
        try:
            first = move.build({"bodies": [source], "move_type": "free", "copy": True, "into": body}, name="copy")[0]
            build.mark(first, mark + ".copy")
            self.doc.recompute([body])
            for obj, suffix, _words in build_import.put(body, told, names, "placed"):
                build.mark(obj, mark + suffix)
            if not body.Shape.Solids:
                raise build.Cannot(tr("{body} cannot be moved or resized like this.", body=source.Label))
        except Exception:
            hidden_out(body)
            raise
        build.mark(body, mark)
        note(body, HOW, how)
        bodies.set_shown(body, False)
        return body

    def _tools_not_used(self, stood_on=lambda body: []):
        """Hidden bodies that no line takes any more (another gap or place, a line that is gone) go: larger copies, moved
        ones, the shapes of STEP files. stood_on(body): what a person built on it."""

        left = [o for key, o in self.ours() if key.endswith(HIDDEN) and o.TypeId == "PartDesign::Body"]
        while left:  # (one that goes can be the last that took another)
            taken = {t.Name for o in self.doc.Objects if "Tools" in o.PropertiesList for t in o.Tools if t is not None}
            taken |= {o.Source.Name for o in self.doc.Objects if getattr(o, "Source", None) is not None
                      and hasattr(o.Source, "Name")}  # fmt: skip
            gone = [body for body in left if not taken.intersection([body.Name] + [o.Name for o in body.Group])
                    and not stood_on(body)]  # fmt: skip
            for body in gone:
                hidden_out(body)
            left = [body for body in left if body not in gone] if gone else []

    def _files_kept(self):
        """{name: stamp} of the STEP files that the lines of the design name, for the next update."""
        out = {}
        for part in self.plan["parts"]:
            for step in part["steps"]:
                told = step.get("import")
                if isinstance(told, dict) and told.get("step") and told.get("stamp"):
                    out[told["step"]] = told["stamp"]
        out.update({one["step"]["step"]: one["step"]["stamp"] for one in self.plan["assemblies"] if "step" in one})
        return out

    def _trees_kept(self):
        """{name: what is in it} of the STEP files that are used part by part: an update can go without the file."""
        names = {one["step"]["step"] for one in self.plan["assemblies"] if "step" in one}
        return {name: self.steps[name]["tree"] for name in sorted(names) if "tree" in self.steps.get(name, {})}

    def _file_colors(self, part, body):
        """A solid with several colors has them on its faces, as the file does."""
        from .. import insert

        told = part["steps"][0].get("import") if part["steps"] else None
        if isinstance(told, dict) and told.get("own") and not part.get("color"):
            found = self.steps.get(told["step"], {}).get("solids") or []
            if told["solid"] < len(found) and body.Shape.Solids:
                insert._colour_body(body, found[told["solid"]].colors)


def _said(thing, names):
    """An origin or a scale, its formulas in the names of the design."""
    if values.is_num(thing):
        return names.text(thing, "") or round(values.number(thing), 9)
    if isinstance(thing, dict):
        return {key: _said(part, names) for key, part in thing.items()}
    return [_said(part, names) for part in thing] if isinstance(thing, list) else thing


def note(obj, prop, text):
    from .. import bodies

    bodies.add_prop(obj, "App::PropertyString", prop, "Fission180")
    setattr(obj, prop, text)


def hidden_out(body):
    """A body among the construction shapes goes, with what its first step stands on."""
    from .. import bodies

    doc, base = body.Document, body.BaseFeature
    bodies.remove_body(body)
    base_out(doc, body, base)


def base_out(doc, body, base):
    """What the first step of a body stood on (the shape of a file, a copy) goes with that step: it is in no body."""
    from .. import bodies

    if base is None or not bodies.alive(base):
        return
    if bodies.alive(body) and body.BaseFeature is base:
        body.BaseFeature = None
    if all(o.TypeId == "App::Part" for o in base.InList):
        doc.removeObject(base.Name)
