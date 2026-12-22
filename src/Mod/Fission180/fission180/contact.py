# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact sets while things move: do two parts run into each other where they stand now?
(Fusion: Enable Contact Sets / Enable All Contact stop a drag, a drive or an animation where
the parts touch.)

joints.overlapping answers that for two parts from nothing; a Watcher is for a whole move: it
reads each part's solids once and then only moves them, and it tells which pairs can touch
when many bodies move against each other (a mechanism). Spec: parity/joints.md, "Contact"."""

import FreeCAD as App

from . import joints, motion_core, warn

TOUCH = 1e-3  # mm: nearer than this is touching, and touching is allowed


class _Solid:
    """One part's solids, moved about without being read again."""

    def __init__(self, part):
        self.part = part
        self.home = joints.global_placement(part)
        self.shape = joints.part_shape(part)
        self.empty = self.shape.isNull() or not self.shape.Solids
        self.volume = 0.0
        self.corners = []
        if self.empty:
            return
        self.shape = self.shape.copy()
        self.own = App.Placement(self.shape.Placement)
        self.volume = joints._volume(self.shape)
        back = self.home.inverse()
        # the box in the part's own frame: its corners say quickly where the part is
        still = self.shape.copy()
        still.Placement = back * self.own
        box = still.BoundBox
        self.corners = [box.getPoint(i) for i in range(8)]

    def at(self, plc):
        moved = plc * self.home.inverse() * self.own
        if not joints.same_place(self.shape.Placement, moved):
            self.shape.Placement = moved
        return self.shape

    def box(self, plc):
        points = [plc.multVec(c) for c in self.corners]
        return (
            min(p.x for p in points),
            min(p.y for p in points),
            min(p.z for p in points),
            max(p.x for p in points),
            max(p.y for p in points),
            max(p.z for p in points),
        )


class Watcher:
    """The pairs of parts a move must not push into each other. Pairs that overlap when it
    starts (built that way) do not count (Fusion lets those move)."""

    def __init__(self, pairs):
        self.solids = {}
        self.hit = None  # the pair that touched last
        self.pairs = []
        for a, b in pairs:
            for part in (a, b):
                if part.Name not in self.solids:
                    self.solids[part.Name] = _Solid(part)
            self.pairs.append((a, b))
        self.pairs = [p for p in self.pairs if not self._meet(p, None)]

    def __bool__(self):
        return bool(self.pairs)

    def _meet(self, pair, places):
        a, b = (self.solids[p.Name] for p in pair)
        if a.empty or b.empty:
            return False
        pa, pb = (
            (places or {}).get(s.part.Name) or joints.global_placement(s.part) for s in (a, b)
        )
        if not motion_core.boxes_meet(a.box(pa), b.box(pb), TOUCH):
            return False
        try:
            sa, sb = a.at(pa), b.at(pb)
            if sa.distToShape(sb)[0] > TOUCH:
                return False
            common = sa.common(sb)
            return joints._volume(common) > max(1e-6, 1e-5 * min(a.volume, b.volume))
        except Exception as exc:
            warn("contact of %s and %s: %s" % (pair[0].Label, pair[1].Label, exc))
            return False

    def blocked(self, places=None):
        """The first pair that runs into each other (`places`: {part name: design placement} of
        those that are not where the document has them), or None."""
        self.hit = None
        for index, pair in enumerate(self.pairs):
            if self._meet(pair, places):
                # (the pair that touched is asked first next time: a held drag stays quick)
                self.pairs.insert(0, self.pairs.pop(index))
                self.hit = pair
                break
        return self.hit


def pairs_between(doc, body_of):
    """The pairs of parts contact can stop when the parts named in `body_of` ({part name: its
    rigid body}) move: parts of different bodies, at least one of them moving, that share an
    active contact set (or any two while Enable All Contact is on)."""
    mode = joints.contact_mode(doc)
    if mode == "off":
        return []
    groups = [joints.parts(doc)] if mode == "all" else [
        [m for m in s.Members if m is not None]
        for s in joints.contact_sets(doc)
        if not getattr(s, "Suppressed", False)
    ]
    pairs, seen = [], set()
    for members in groups:
        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                one, other = body_of.get(a.Name), body_of.get(b.Name)
                if one == other or joints._related(a, b):
                    continue
                key = frozenset((a.Name, b.Name))
                if len(key) == 2 and key not in seen:
                    seen.add(key)
                    pairs.append((a, b))
    return pairs
