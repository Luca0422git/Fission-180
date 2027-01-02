# SPDX-License-Identifier: LGPL-2.1-or-later
"""A board from a list of operations with names: parts "R1", pads "R1.1", nets "GND", millimetres.

    done = run(design, [{"do": "outline", "size": [40, 25]}, {"do": "arrange"}, ...])
    done.report()                   what changed, as a dict for an answer

The catalogue (ai/catalog/electronics_tools.py) says what each takes; the work is done by board_ops.py, auto_place.py and
autoroute.py, the same as for the board editor. Places: x to the right, y up from the board's zero, as the editor shows them."""

# Only the AI's tools and tests read what this file says (ai/actions/electronics_*actions.py): it stays English.
# no-tr: begin

import importlib
import math

from . import auto_place, auto_text, board_ops, place, script
from .script import Refused, mm, near, nm
from .script_sch import made_up, shown

EDGE = board_ops.EDGE


def engine(name):
    """A module of ecad/ that may not be there (yet), else None."""
    try:
        return importlib.import_module("." + name, __package__)
    except ImportError:
        return None


def spot(design, at):
    """(x, y) in nm on the board of a place as a person says it: from the board's zero (the 3D board's origin), y up."""
    ox, oy = design.link.origin
    return ox + nm(at[0]), oy - nm(at[1])


def told(design, x, y):
    ox, oy = design.link.origin
    return [mm(x - ox), mm(oy - y) + 0]


def net_named(board, name, most=None):
    """The board's full name of the net a person calls `name`."""
    nets = {pad.net for fp in board.footprints for pad in fp.pads if pad.net} | {net for net in board.nets if net}
    if name in nets:
        return name
    if "/" + name in nets:
        return "/" + name
    found = [one for one in nets if one.rsplit("/", 1)[-1] == name or one.lower() == name.lower()]
    if len(found) == 1:
        return found[0]
    if found:
        raise Refused("there are several nets called %s: %s" % (name, ", ".join(sorted(found))))
    raise Refused("there is no net %s on the board%s" % (name, near(name, sorted(shown(n) for n in nets if not made_up(n)))))


def footprint(design, name):
    try:
        return board_ops.footprint(design, name)
    except board_ops.BoardError:
        names = sorted((fp.reference for fp in design.board.footprints if fp.reference), key=board_ops.natural)
        low = [fp for fp in design.board.footprints if fp.reference.lower() == name.lower()]
        if len(low) == 1:
            return low[0]
        raise Refused("there is no part %s on the board%s" % (name, near(name, names))) from None


def pads_named(design, text):
    """[(footprint, pad)] of "R1.1" or "U1.VCC"."""
    reference, _dot, wanted = text.partition(".")
    fp = footprint(design, reference)
    found = [pad for pad in fp.pads if pad.number == wanted and pad.kind != "npth"]
    found = found or [pad for pad in fp.pads if pad.pin_name and pad.pin_name.lower() == wanted.lower()]
    if not found:
        raise Refused("%s has no pad %s: it has %s" % (fp.reference, wanted, ", ".join(
            dict.fromkeys(pad.number + (" " + pad.pin_name if pad.pin_name not in ("", "~") else "") for pad in fp.pads if pad.number))))
    return [(fp, pad) for pad in found]


class Script:
    def __init__(self, design):
        self.design, self.board = design, design.board
        self.notes, self.changed, self.outlined = [], [], False
        self.named = set()  # parts that moved: their names look for a place
        self.steps = {name: getattr(self, "do_" + name) for name in (
            "outline", "cutout", "hole", "layers", "arrange", "place", "lock", "route", "autoroute", "via", "pour", "keepout",
            "unroute", "rules", "net_class", "text", "delete", "route_pair", "fanout", "replace", "dimension", "draw", "slice", "split", "miter",
            "optimize", "stitch")}

    # -- the board itself
    def _pieces(self, op):
        at = op.get("at", [0, 0])
        if "diameter" in op:
            if "radius" in op:
                raise Refused("radius rounds the corners of size; a round board has only diameter")
            return board_ops.circle(*spot(self.design, at), nm(op["diameter"]) // 2)
        if "points" in op:
            if "at" in op or "radius" in op:
                raise Refused("points are the corners themselves: leave at and radius away")
            return board_ops.polygon([spot(self.design, p) for p in op["points"]])
        wide, high = op["size"]
        if wide <= 0 or high <= 0:
            raise Refused("size is [width, height], both more than 0")
        x1, y1 = spot(self.design, at)
        return board_ops.rectangle(x1, y1 - nm(high), x1 + nm(wide), y1, nm(op.get("radius", 0)))

    def do_outline(self, op):
        self.changed += board_ops.set_outline(self.design, self._pieces(op)) or []
        self.outlined = True

    def do_cutout(self, op):
        self.changed += board_ops.add_cutout(self.design, self._pieces(op)) or []

    def do_hole(self, op):
        if ("net" in op) and "pad" not in op:
            raise Refused("a bare hole has no net: give pad, the diameter of its copper ring")
        net = net_named(self.board, op["net"]) if "net" in op else ""
        self.changed += board_ops.add_mounting_hole(self.design, *spot(self.design, op["at"]), nm(op["diameter"]), nm(op.get("pad", 0)), net) or []

    def do_layers(self, op):
        if "count" in op:
            board_ops.set_layer_count(self.design, op["count"])
        if "thickness" in op:
            board_ops.set_thickness(self.design, nm(op["thickness"]))

    # -- parts
    def _uids(self, refs):
        return [footprint(self.design, one).uid for one in refs]

    def do_arrange(self, op):
        board = self.board
        if not board.footprints:
            raise Refused("there are no parts on the board: place them in the schematic first (electronics_schematic)")
        uids = self._uids(op["refs"]) if "refs" in op else None
        moving = [fp for fp in board.footprints if not fp.locked and (uids is None or fp.uid in uids)]
        if not moving:
            raise Refused("every part is locked: unlock some first")
        loops = [points for _uids_, points, closed in board_ops.edge_loops(board) if closed]
        found = auto_place.propose(board, [fp.uid for fp in moving], loops or None)
        moved = {fp.uid for fp in moving}
        loose = [t for t in board.tracks + board.vias if not t.locked]
        if loose and self._hangs(moved):
            gone = board_ops.rip_up(self.design, all=True)
            self.notes.append("The parts moved: %d traces and vias were taken away." % len(gone))
        dx = dy = 0
        if found.outline and not loops:  # (its lower left corner is the board's zero)
            left, _top, _right, bottom = found.outline
            dx, dy = self.design.link.origin[0] - left, self.design.link.origin[1] - bottom
        if dx or dy:
            fixed = [fp for fp in board.footprints if fp.uid not in moved]
            if fixed:
                dx = dy = 0
        for uid, (x, y, angle) in found.places.items():
            board_ops.move_to(self.design, uid, x + dx, y + dy, angle, follow=False)
            self.changed.append(uid)
            self.named.add(uid)
        if found.outline and not loops:
            left, top, right, bottom = found.outline
            board_ops.set_outline(self.design, board_ops.rectangle(left + dx, top + dy, right + dx, bottom + dy, script.MM))
            self.outlined = True
        if found.crowded:
            names = [fp.reference for fp in board.footprints if fp.uid in found.crowded]
            self.notes.append("There was no free place on the board for %s: make it larger, or place them by hand." % ", ".join(names))

    def _hangs(self, uids):
        nets = {pad.net for fp in self.board.footprints if fp.uid in uids for pad in fp.pads if pad.net}
        return any(t.net in nets for t in self.board.tracks + self.board.vias)

    def do_place(self, op):
        design = self.design
        for name in op["refs"]:
            fp = footprint(design, name)
            self.named.add(fp.uid)
            if "at" in op:
                self.changed += board_ops.move_to(design, fp.uid, *spot(self.design, op["at"]))
            if "by" in op:
                self.changed += board_ops.move(design, [fp.uid], nm(op["by"][0]), -nm(op["by"][1]))
            if "side" in op and op["side"] != fp.side:
                self.changed += board_ops.flip(design, [fp.uid]) or []
            if "angle" in op and (op["angle"] - fp.angle) % 360:
                self.changed += board_ops.turn(design, [fp.uid], op["angle"] - fp.angle) or []

    def do_lock(self, op):
        uids = self._uids(op.get("refs", ()))
        if op.get("everything"):
            uids += [fp.uid for fp in self.board.footprints]
        nets = {net_named(self.board, one) for one in op.get("nets", ())}
        uids += [one.uid for one in self.board.tracks + self.board.vias if one.net in nets]
        self.changed += board_ops.lock(self.design, uids, op.get("on", True))

    # -- copper
    def do_route(self, op):
        design, copper = self.design, self.board.copper
        layer = op.get("layer")
        if layer:
            board_ops.need_layer(self.board, layer, copper=True)
        width = nm(op["width"]) if "width" in op else None
        net = net_named(self.board, op["net"]) if "net" in op else None
        if "points" not in op:
            routes = self._router()
            if "from" in op:
                one, two = pads_named(design, op["from"]), pads_named(design, op["to"])
                if not one[0][1].net or one[0][1].net != two[0][1].net:
                    raise Refused("%s is on %s and %s on %s: a track joins pads of one net. Nets are made in the schematic" % (
                        op["from"], shown(one[0][1].net) or "no net", op["to"], shown(two[0][1].net) or "no net"))
                done = routes.route(design, nets=[one[0][1].net], ends=(one, two), layer=layer, width=width)
            else:
                if net is None:
                    raise Refused("route needs points, from and to, or net")
                done = routes.route(design, nets=[net], layer=layer, width=width)
            self.changed += done.uids
            if done.left and not done.uids:
                raise Refused("found no way: %s" % self._left(done))
            self.notes += done.notes
            if done.left:
                self.notes.append("Not all of it could be routed: %s." % self._left(done))
            return
        points = [list(p) for p in op["points"]]
        for end, where in (("from", 0), ("to", len(points))):
            if end in op:
                fp, pad = pads_named(design, op[end])[0]
                x, y = place.pad_position(fp, pad)
                points.insert(where, told(design, x, y))
                net = net or pad.net or None
        layer = layer or self._layer_at(points[0]) or copper[0]
        if len(points) < 2:
            raise Refused("a track needs two points")
        run = [spot(self.design, points[0])]
        for point in points[1:]:
            here = spot(self.design, point)
            run.append(here)
            if len(point) == 3 and point[2] != layer:
                board_ops.need_layer(self.board, point[2], copper=True)
                self.changed += board_ops.add_track(design, run, layer, width, net)
                net = net or board_ops.net_at(design, *run[0], layer) or None
                self.changed += board_ops.add_via(design, *here, net)
                run, layer = [here], point[2]
        if len(run) > 1:
            self.changed += board_ops.add_track(design, run, layer, width, net)

    def _layer_at(self, point):
        x, y = spot(self.design, point)
        return next((one for one in self.board.copper if board_ops.net_at(self.design, x, y, one)), None)

    def _router(self):
        found = engine("autoroute")
        if found is None:
            raise Refused("finding a way by itself is not there yet: give points")
        return found

    def _left(self, done):
        return ", ".join("%s (%s to %s)" % (shown(net), a, b) for net, a, b in done.left[:6])

    def do_route_pair(self, op):
        from . import route_bundle

        design = self.design
        one, two = pads_named(design, op["from"])[0], pads_named(design, op["to"])[0]
        if one[1].net != two[1].net:
            raise Refused("%s is on %s and %s on %s: a pair goes from a pad to one of the same signal" % (
                op["from"], shown(one[1].net) or "no net", op["to"], shown(two[1].net) or "no net"))
        layer = op.get("layer") or next(iter(board_ops.pad_layers(one[1], self.board.copper)))
        board_ops.need_layer(self.board, layer, copper=True)
        bundle = route_bundle.pair(design, *(round(v) for v in place.pad_position(*one)), layer)
        to = tuple(round(v) for v in place.pad_position(*two))
        for point in op.get("points", ()):
            bundle.change_layer(point[2] if len(point) == 3 else None, at=spot(design, point))
        there = board_ops.pad_layers(two[1], self.board.copper)
        if bundle.layer not in there:
            start = bundle.done[-1].vias[0] if bundle.done else None
            begun = (start.x, start.y) if start else place.pad_position(*one)
            bundle.change_layer(there[0], at=[round((a + b) / 2) for a, b in zip(begun, to)])
        made = bundle.move(*to)
        if bundle.swapped:
            made = bundle.cross_over(*to)
        if not made.reached:
            raise Refused("found no way for the pair: %s" % (made.why or "it does not come to these pads side by side"))
        bundle.fix()
        said = "%s: %s mm long, skew %.3g mm%s." % (
            " and ".join(shown(net) for net in bundle.nets), " and ".join("%.4g" % (long / 1e6) for long in bundle.lengths().values()), bundle.skew / 1e6,
            ", %d vias" % (2 * len(bundle.done)) if bundle.done else "")
        self.changed += bundle.commit(design)
        self.notes.append(said)

    def do_fanout(self, op):
        from . import tidy

        net = net_named(self.board, op["net"]) if "net" in op else None
        done = tidy.fanout(self.design, tidy.pads_of(self.design, self._uids(op["refs"]) if "refs" in op else None, net))
        self.changed += done.uids
        self.notes.append(done.words())

    def do_replace(self, op):
        from . import swap_footprint

        uids = self._uids(op["refs"])
        many = swap_footprint.choices(self.design, uids)
        found = next((one for one in many if op["footprint"] in (one.id, one.name)), None)
        if found is None:
            names = [one.name for one in many]
            raise Refused("there is no footprint %s with the same pins%s" % (op["footprint"], near(op["footprint"], names)))
        self.changed += swap_footprint.replace(self.design, uids, found)

    def do_dimension(self, op):
        a, b = (spot(self.design, point) for point in op["points"])
        self.changed += board_ops.add_dimension(self.design, a, b, spot(self.design, op["at"]), op.get("way", "parallel"), op.get("layer", "Dwgs.User"))

    def do_autoroute(self, op):
        nets = [net_named(self.board, one) for one in op["nets"]] if "nets" in op else None
        done = self._router().route(self.design, nets=nets)
        self.changed += done.uids
        self.notes += done.notes
        if done.left:
            more = " and %d more" % (len(done.left) - 6) if len(done.left) > 6 else ""
            self.notes.append("Could not route %s%s. %s" % (self._left(done), more, " ".join(done.tips)))

    def do_via(self, op):
        size, drill = (nm(op[key]) if key in op else None for key in ("diameter", "drill"))
        net = net_named(self.board, op["net"]) if "net" in op else None
        self.changed += board_ops.add_via(self.design, *spot(self.design, op["at"]), net, size, drill)

    def do_pour(self, op):
        net = net_named(self.board, op["net"])
        layers = op.get("layers") or [self.board.copper[-1]]
        for one in layers:
            board_ops.need_layer(self.board, one, copper=True)
        settings = {"connect": op.get("connect", "thermal"), "priority": board_ops.priority_of(op.get("rank", 6 if "points" not in op else 5))}
        if "clearance" in op:
            settings["clearance"] = nm(op["clearance"])
        for layer in layers:  # (one for each: the same area of another net there is replaced)
            old = [z for z in self.board.zones if z.keepout is None and z.layers == [layer] and z.net == net and z.priority == settings["priority"]]
            if "points" not in op and old:
                board_ops.set_zone(self.design, old[0], **settings)
                self.changed.append(old[0].uid)
            elif "points" in op:
                self.changed += board_ops.add_zone(self.design, [spot(self.design, p) for p in op["points"]], [layer], net, **settings)
            else:
                self.changed += board_ops.pour_from_outline(self.design, [layer], net, **settings)

    def do_keepout(self, op):
        self.changed += board_ops.add_keepout(self.design, [spot(self.design, p) for p in op["points"]], op.get("layers") or list(self.board.copper))

    def do_unroute(self, op):
        if op.get("everything"):
            gone = board_ops.rip_up(self.design, all=True)
        elif "at" in op:
            gone = board_ops.rip_up(self.design, board_ops.connected(self.design, self._track_at(op["at"], vias=True)))
        else:
            if "net" not in op and "nets" not in op:
                raise Refused("unroute needs net, nets, at or everything: true")
            gone = []
            for name in ([op["net"]] if "net" in op else []) + list(op.get("nets", ())):
                gone += board_ops.rip_up(self.design, net=net_named(self.board, name))
        self.notes.append("%d traces and vias taken away." % len(gone))

    # -- traces that are there
    def _track_at(self, at, vias=False):
        """The uid of the trace (or via) at a place."""
        x, y = spot(self.design, at)
        found = []
        for one in self.board.tracks:
            px, py = board_ops.nearest_on_track(one, x, y)[:2]
            found.append((max(0, math.dist((px, py), (x, y)) - one.width / 2), one.uid))
        found += [(max(0, math.dist((one.x, one.y), (x, y)) - one.size / 2), one.uid) for one in self.board.vias if vias]
        far, uid = min(found, default=(1e12, ""))
        if far > 100_000:
            raise Refused("there is no trace at %s, %s" % tuple(at[:2]))
        return uid

    def do_slice(self, op):
        from . import tidy

        for layer in op.get("layers") or ():
            board_ops.need_layer(self.board, layer, copper=True)
        a, b = (spot(self.design, point) for point in op["points"])
        self.changed += tidy.cut(self.design, a, b, nm(op.get("width", 0)), op.get("layers"))

    def do_split(self, op):
        self.changed += board_ops.split_track(self.design, self._track_at(op["at"]), *spot(self.design, op["at"]))

    def do_miter(self, op):
        from . import tidy

        self.changed += tidy.miter(self.design, *spot(self.design, op["at"]), nm(op.get("radius", 1)), op.get("way") == "round")

    def do_optimize(self, op):
        from . import tidy

        nets = [net_named(self.board, one) for one in op["nets"]] if "nets" in op else None
        uids = None if nets is None else [one.uid for one in self.board.tracks if one.net in nets]
        count = tidy.optimize(self.design, uids) if uids or nets is None else 0
        self.notes.append("%d pieces of traces taken together; the copper is as it was." % count)

    def do_stitch(self, op):
        from . import stitch

        pour = engine("pour")
        if pour is not None and any(z.keepout is None and not z.fresh for z in self.board.zones):
            pour.fill(self.design)
        sizes = {inner: nm(op[key]) for key, inner in (("pitch", "pitch"), ("diameter", "size"), ("drill", "drill")) if key in op}
        made = stitch.stitch(self.design, net_named(self.board, op["net"]), **sizes)
        self.changed += made
        self.notes.append("%d vias join the pours of %s." % (len(made), op["net"]))

    # -- rules
    def do_rules(self, op):
        names = {"clearance": "clearance", "width": "track", "edge": "edge_clearance", "annular": "annular", "via": "via", "drill": "drill"}
        board_ops.set_rules(self.design, **{names[key]: nm(value) for key, value in op.items() if key in names})
        first = self.design.rules.classes[0]
        low = {"clearance": "clearance", "width": "track", "via": "via", "drill": "via_drill"}
        rise = {low[key]: nm(op[key]) for key in low if key in op and getattr(first, low[key]) < nm(op[key])}
        if rise:  # (new tracks are never below the smallest)
            board_ops.set_class(self.design, first.name, **rise)

    def do_net_class(self, op):
        names = {"clearance": "clearance", "width": "track", "via": "via", "drill": "via_drill"}
        values = {names[key]: nm(value) for key, value in op.items() if key in names}
        board_ops.set_class(self.design, op["name"], **values)
        if op.get("nets"):
            board_ops.assign_class(self.design, [net_named(self.board, one) for one in op["nets"]], op["name"])

    # -- the rest
    def do_text(self, op):
        layer = op.get("layer", "F.SilkS")
        self.changed += board_ops.add_text(self.design, op["text"], *spot(self.design, op["at"]), layer, nm(op.get("height", 1)), angle=op.get("angle", 0)) or []

    def do_draw(self, op):
        kind, points = script.shape(op)
        layer = op.get("layer", "F.SilkS")
        if layer == EDGE:
            raise Refused("the board's edge is made with outline and cutout")
        if op.get("fill") and kind in ("line", "arc"):
            raise Refused("%s has no inside to fill" % kind)
        kind = "polyline" if kind == "line" and len(points) > 2 else kind
        self.changed += board_ops.add_graphic(
            self.design, kind, [spot(self.design, p) for p in points], layer, nm(op.get("width", 0.15)), "solid" if op.get("fill") else "")

    def do_delete(self, op):
        uids = self._uids(op.get("refs", ()))
        if "at" in op:
            uids.append(self._thing_at(*spot(self.design, op["at"])))
        board_ops.delete(self.design, uids)

    def _thing_at(self, x, y):
        """The uid of the smallest thing at a point: a track, a via, a text or drawing, a hole, a pour."""
        best = []
        for kind, thing in board_ops.everything(self.board):
            if kind == "track":
                px, py = board_ops.nearest_on_track(thing, x, y)[:2]
                if (px - x) ** 2 + (py - y) ** 2 <= (thing.width / 2 + 100_000) ** 2:
                    best.append((1, thing.uid))
                continue
            if thing in best or (kind == "graphic" and thing.layer == EDGE):
                continue
            box = board_ops.thing_box(kind, thing)
            if box and box[0] - 100_000 <= x <= box[2] + 100_000 and box[1] - 100_000 <= y <= box[3] + 100_000:
                rank = {"via": 0, "graphic": 2, "footprint": 3, "zone": 4}[kind]
                best.append((rank + (box[2] - box[0]) * (box[3] - box[1]) / 1e18, thing.uid))
        if not best:
            raise Refused("there is nothing at %s, %s" % tuple(told(self.design, x, y)))
        return min(best)[1]

    # -- the end
    def finish(self):
        if self.named:
            auto_text.arrange(self.design, self.named)
        pour = engine("pour")
        if pour is not None and any(z.keepout is None and not z.fresh for z in self.board.zones):
            pour.fill(self.design)
        return self

    def report(self):
        out, changed = {}, set(self.changed)
        parts = {fp.reference or fp.name: told(self.design, fp.x, fp.y) + [fp.angle] + (["back"] if fp.side == "back" else [])
                 for fp in self.board.footprints if fp.uid in changed}
        if parts:
            out["parts"] = parts
        if self.outlined or parts:
            out["board"] = size(self.design)
        tracks = [t for t in self.board.tracks if t.uid in changed]
        vias = [v for v in self.board.vias if v.uid in changed]
        if tracks or vias:
            out["routed"] = {"nets": sorted({shown(t.net) for t in tracks + vias}), "tracks": len(tracks), "vias": len(vias)}
        left = open_connections(self.design)
        if left is not None:
            out["not_routed"] = left if left else "nothing: every net is routed"
        outside = outside_board(self.design)
        if outside:
            out["outside_the_board"] = outside
        if self.notes:
            out["notes"] = list(dict.fromkeys(self.notes))
        return out


def size(design):
    """The board's size and place for an answer."""
    points = [p for _uids, ring, _closed in board_ops.edge_loops(design.board) for p in ring]
    if not points:
        return "no outline yet"
    x1, y1 = min(p[0] for p in points), min(p[1] for p in points)
    x2, y2 = max(p[0] for p in points), max(p[1] for p in points)
    return {"size": [mm(x2 - x1), mm(y2 - y1)], "lower_left": told(design, x1, y2)}


def outside_board(design):
    """The names of parts whose place is not on the board."""
    loops = [points for _uids, points, closed in board_ops.edge_loops(design.board) if closed]
    if not loops:
        return []
    return [fp.reference for fp in design.board.footprints if fp.reference and not board_ops.inside(loops[0], fp.x, fp.y)]


def open_connections(design, most=40):
    """["GND: J1.2 - D1.1", ...]: what copper does not join yet; None where nobody can tell."""
    connect = engine("connect")
    if connect is None:
        return None
    names = {}
    for fp in design.board.footprints:
        for n, pad in enumerate(fp.pads):
            names[pad.uid or "%s/%d" % (fp.uid, n)] = "%s.%s" % (fp.reference, pad.number)
    out = []
    for net, one, two, uid1, uid2 in connect.Connections(design.board).airwires():
        ends = [names.get(uid) or "copper at %s, %s" % tuple(told(design, *at)) for uid, at in ((uid1, one), (uid2, two))]
        out.append("%s: %s - %s" % (shown(net), ends[0], ends[1]))
    return out[:most] + (["and %d more" % (len(out) - most)] if len(out) > most else [])


def run(design, ops):
    one = Script(design)
    script.run(one.steps, ops)
    return one.finish()
# no-tr: end
