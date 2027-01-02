# SPDX-License-Identifier: LGPL-2.1-or-later
"""The parts of a design's own library changed by a list of operations with names and millimetres (the AI's tool electronics_part; a
test, a macro). The steps are lib_ops.py's. Without FreeCAD.

    run(design, [{"do": "copy", "part": "LED 0805", "name": "My LED"}, {"do": "set", "part": "My LED", "value": "Red"}], models)

`models(design, name, op)` puts a file's or a body's shape on a part (electronics_library: it needs FreeCAD) and returns a Did."""

# Only the AI's tools and tests read what this file says (ai/actions/electronics_*actions.py): it stays English.
# no-tr: begin

from . import lib_ops, model as m, script
from .script import Refused, nm

INFO = {"description": "description", "category": "category", "value": "value", "datasheet": "datasheet", "checked_with": "facts",
        "license": "license", "source": "source", "prefix": "prefix"}


class Script:
    def __init__(self, design, models=None, loans=None):
        self.design, self.models, self.loans = design, models, loans or {}
        self.touched, self.gone, self.notes = [], [], []
        self.updated = None
        self.steps = {name[4:]: getattr(self, name) for name in dir(self) if name.startswith("_do_")}

    # -- helpers
    def name(self, op):
        """The part's name as it is written in the library."""
        try:
            return lib_ops.find(self.design, op["part"]).name
        except lib_ops.NotPossible as exc:
            names = [part.name for shelf in lib_ops.shelves(self.design) for part in shelf.parts]
            raise Refused(str(exc).rstrip(".") + script.near(op["part"], names)) from None

    def did(self, did, name=None):
        for note in getattr(did, "notes", ()):
            if note not in self.notes:
                self.notes.append(note)
        if name is not None:
            self.touch(name)
        return did

    def touch(self, name):
        if name not in self.touched:
            self.touched.append(name)

    # -- parts
    def _do_copy(self, op):
        self.did(lib_ops.copy_part(self.design, self.name(op), op["name"]))
        self.touch(op["name"].strip())

    def _do_variant(self, op):
        self.did(lib_ops.new_variant(self.design, self.name(op), op["name"]))
        self.touch(op["name"].strip())

    def _do_rename(self, op):
        old = self.name(op)
        new = lib_ops.rename(self.design, old, op["name"]).thing.name
        self.touched = [one for one in self.touched if one != old]
        self.touch(new)

    def _do_delete(self, op):
        library, names = self.design.library, {part.name for part in self.design.library.parts}
        for kind, many in (("symbol", library.symbols), ("footprint", library.footprints)):
            bare = next((one for one in many if op["part"] in (one.id, one.name)), None)
            if op["part"] not in names and bare is not None:  # (a drawing no part uses)
                self.did(lib_ops.delete_drawing(self.design, kind, bare.id))
                self.gone.append(op["part"])
                return
        name = self.name(op)
        self.did(lib_ops.delete_part(self.design, name))
        self.touched = [one for one in self.touched if one != name]
        self.gone.append(name)

    def _do_set(self, op):
        name = self.name(op)
        for key, inner in INFO.items():
            if key in op:
                self.did(lib_ops.set_info(self.design, name, inner, op[key]), name)
        for key, value in (op.get("fields") or {}).items():
            self.did(lib_ops.set_info(self.design, name, str(key), str(value)), name)

    # -- the symbol
    def _do_pins(self, op):
        name = self.name(op)
        rows = [dict(one) for one in op["pins"]]
        if op.get("keep"):
            new = {str(one["number"]) for one in rows}
            rows = [one for one in lib_ops.pin_rows(lib_ops.symbol_of(self.design, lib_ops.find(self.design, name))) if one["number"] not in new] + rows
        self.did(lib_ops.set_pins(self.design, name, rows), name)

    # -- the footprint
    def _do_package(self, op):
        name = self.name(op)
        if "footprint" in op:
            names = [one for one, _words in lib_ops.footprint_names(self.design)]
            wanted = op["footprint"]
            if wanted not in names:
                wanted = next((one for one in names if one.split(":")[-1] == wanted), wanted)
            if wanted not in names:
                raise Refused("there is no footprint %r%s" % (op["footprint"], script.near(op["footprint"], [one.split(":")[-1] for one in names])))
            self.did(lib_ops.use_footprint(self.design, name, wanted), name)
        else:
            self.did(lib_ops.use_family(self.design, name, op["package"]["family"], op["package"].get("sizes")), name)

    def _do_pads(self, op):
        name = self.name(op)
        if op.get("replace"):
            footprint = lib_ops.footprint_of(self.design, lib_ops.find(self.design, name))
            if footprint is not None and footprint.pads:
                self.did(lib_ops.delete(self.design, name, "footprint", [("pad", n) for n in range(len(footprint.pads))]))
        for one in op["pads"]:
            x, y = one["at"]
            width, height = one.get("size") or (one.get("drill"), one.get("drill"))
            if width is None:
                raise Refused("pad %s needs its size [width, height]" % one.get("number", ""))
            self.did(lib_ops.add_pad(
                self.design, name, nm(x), -nm(y), nm(width), nm(height), kind=one.get("kind", "smd"), number=one.get("number", ""), drill=nm(one.get("drill", 0)),
                shape=one.get("shape", ""), angle=one.get("angle", 0)), name)

    def _do_outline(self, op):
        name = self.name(op)
        self.did(lib_ops.draw_outline(self.design, name, nm(op["size"][0]), nm(op["size"][1]), nm(op.get("courtyard", 0.25))), name)

    def _do_draw_symbol(self, op):
        self._draw(op, "symbol")

    def _do_draw_footprint(self, op):
        self._draw(op, "footprint")

    def _draw(self, op, side):
        """A shape or a text on the symbol, or on the footprint's silkscreen: as the editor's Line, Circle, Text... draw them."""
        name, up = self.name(op), -1  # (y up; a symbol has it up itself)
        flat = side == "footprint"
        points = [(nm(x), nm(y) * (up if flat else 1)) for x, y in op["points"]]
        if op.get("replace"):
            part = lib_ops.find(self.design, name)
            owner = lib_ops.footprint_of(self.design, part) if flat else lib_ops.symbol_of(self.design, part)
            if owner is not None and owner.graphics:
                self.did(lib_ops.delete(self.design, name, side, [("graphic", n) for n in range(len(owner.graphics))]))
        layer = "F.SilkS" if flat else ""
        if "text" in op:
            high = 1_000_000 if flat else 1_270_000
            style = m.TextStyle(height=high, width=high if flat else 0, thickness=150_000 if flat else 0, justify="left")
            made = [m.Graphic("text", points[:1], text=op["text"], style=style, layer=layer)]
        else:
            kind, _points = script.shape(op)
            if flat and kind == "line":
                made = [m.Graphic("line", [a, b], width=120_000, layer=layer) for a, b in zip(points, points[1:])]
            else:
                made = [m.Graphic("polyline" if kind == "line" else kind, points, width=120_000 if flat else 254_000, layer=layer)]
        for one in made:
            self.did(lib_ops.add_graphic(self.design, name, side, one), name)

    def _do_connect(self, op):
        name = self.name(op)
        if op.get("by_name"):
            self.did(lib_ops.connect_by_name(self.design, name), name)
        for pin, pads in (op.get("pads") or {}).items():
            self.did(lib_ops.connect(self.design, name, str(pin), pads if isinstance(pads, list) else [pads]), name)

    # -- 3D and simulation
    def _do_model(self, op):
        name = self.name(op)
        if op.get("none"):
            self.did(lib_ops.remove_model(self.design, name), name)
            return
        if "file" in op or "body" in op:
            if self.models is None:
                raise Refused("3D models need FreeCAD")
            self.did(self.models(self.design, name, op), name)
        if "at" in op or "turn" in op:
            self.did(lib_ops.set_model(self.design, name, offset=op.get("at"), rotate=op.get("turn")), name)

    def _do_spice(self, op):
        name = self.name(op)
        self.did(lib_ops.set_spice(self.design, name, op["device"], op.get("pins", ()), op.get("model", ""), op.get("card", "")), name)

    # -- the placed ones
    def _do_update(self, op):
        names = [self.name({"part": one}) for one in op["parts"]] if op.get("parts") else None
        if names is None:
            for part in self.did(lib_ops.renew(self.design, self.loans)).changed:
                self.touch(part.name)
        did = self.did(lib_ops.update_placed(self.design, names))
        self.updated = (self.updated or 0) + len(did.changed)

    # -- the end
    def report(self):
        parts = []
        for name in self.touched:
            part = lib_ops.find(self.design, name)
            symbol, footprint = lib_ops.symbol_of(self.design, part), lib_ops.footprint_of(self.design, part)
            license_, source = lib_ops.origin_of(self.design, part)
            one = {"part": part.name, "pins": len(symbol.pins), "pads": len(footprint.pads) if footprint is not None else 0}
            if footprint is not None:
                joined = lib_ops.connections(part, symbol, footprint)
                if any(pads != [pin] for pin, pads in joined.items()):
                    one["pin_to_pads"] = joined
                one["model"] = bool(footprint.models)
            one["license"], one["source"] = license_ or "not stated", source or "not stated"
            gaps = lib_ops.gaps(self.design, part)
            one["can_be_placed"] = not any(serious for serious, _text in gaps)
            if gaps:
                one["open"] = [text for _serious, text in gaps]
            parts.append(one)
        out = {"parts": parts, "deleted": self.gone, "notes": self.notes}
        if self.updated is not None:
            out["placed_changed"] = self.updated
        return {key: value for key, value in out.items() if value or key == "placed_changed"}


def run(design, ops, models=None, loans=None):
    """Does all of them on `design` (Refused: some are done; the caller takes them back). `loans`: what the libraries on this computer
    have now for the parts taken from them (lib_ops.renew), for `update` without parts."""
    one = Script(design, models, loans)
    script.run(one.steps, ops)
    return one
# no-tr: end
