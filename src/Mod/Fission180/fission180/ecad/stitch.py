# SPDX-License-Identifier: LGPL-2.1-or-later
"""Stitching vias: a grid of vias that joins the pours of one net on two or more layers.

    spots(design, net, pitch, size, drill)      [(x, y)]: where one may stand
    stitch(design, net, pitch, size, drill)     puts them there; the vias' uids

A via stands where its whole ring lies in filled copper of the net on at least two layers, keeps the rules to everything
else (route.World) and touches no pad, trace or via of the net itself: those are joined already."""

from . import board_ops, geom, model, poly
from .netrules import NetRules
from .route import World
from ..i18n import tr

MOST = 20_000  # places looked at


def spots(design, net, pitch=2_540_000, size=0, drill=0, cancel=None):
    size, drill = _sizes(design, net, size, drill)
    if pitch < size:
        raise board_ops.BoardError(tr("The vias would touch each other: the distance is less than their diameter."))
    pours = {}
    for zone in design.board.zones:
        if zone.net == net and zone.keepout is None:
            for layer, polygons in zone.filled.items():
                pours.setdefault(layer, []).extend(polygons)
    pours = {layer: polygons for layer, polygons in pours.items() if polygons}
    if len(pours) < 2:
        named = net or tr("No net")
        raise board_ops.BoardError(
            tr("{net} has filled pours on one layer only: stitching vias need two.", net=named) if pours
            else tr("{net} has filled pours on no layer: stitching vias need two.", net=named))
    boxes = [poly.bounds(polygons) for polygons in pours.values()]
    x1, y1, x2, y2 = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    if ((x2 - x1) // pitch + 1) * ((y2 - y1) // pitch + 1) > MOST:
        raise board_ops.BoardError(tr("That would be more than {count} places: take a larger distance.", count=MOST))
    inside = {layer: poly.offset(polygons, -(size // 2)) for layer, polygons in pours.items()}  # where a via's middle may be
    world, out = World(design), []
    y = -(-y1 // pitch) * pitch
    while y <= y2:
        x = -(-x1 // pitch) * pitch
        while x <= x2:
            if cancel is not None and cancel():
                return []
            if sum(poly.contains(area, x, y) for area in inside.values()) > 1 and _free(world, x, y, size, drill, net):
                out.append((x, y))
            x += pitch
        y += pitch
    return out


def _sizes(design, net, size, drill):
    own = NetRules(design.rules).via(net)
    size, drill = int(size or own[0]), int(drill or own[1])
    if drill >= size:
        raise board_ops.BoardError(tr("A via's hole is smaller than the via."))
    return size, drill


def _free(world, x, y, size, drill, net):
    ring = geom.disc(x, y, size)
    for layer in world.copper:
        for item in world.items.near(layer, ring.bounds, 0):
            if item.kind != "zone" and item.net == net and geom.touches(ring, item.shape):
                return False
    return not world.via_blocks(x, y, size, drill, net)


def stitch(design, net, pitch=2_540_000, size=0, drill=0, cancel=None):
    size, drill = _sizes(design, net, size, drill)
    found = spots(design, net, pitch, size, drill, cancel)
    if not found and not (cancel is not None and cancel()):
        raise board_ops.BoardError(tr("There is no free place for a stitching via of {net}: try a smaller distance or a smaller via.", net=net))
    made = []
    for x, y in found:
        via = model.Via(x, y, size, drill, net=net, uid=model.new_uid())
        design.board.vias.append(via)
        made.append(via.uid)
    if made:
        board_ops.stale(design)
    return made
