# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does this lid screw on this jar? Two bodies with modeled threads, compared by the threads'
own profiles (thread.Layout), without a boolean: the play on each flank, and how far one of
them has to be turned so that its ridges lie in the other's grooves.

Two threads fit at one angle only (a thread starts at the end of its face, so two parts drawn in
place mostly do not mesh as they stand). An AI looked for that angle by turning the lid twelve
times and asking for the overlap each time (jar lid, 2026-12-22). One turn moves a thread along
by its pitch, so the angle follows from where the two grooves are.

No Qt here. Taper threads (NPT) are left out: they are meant to jam.
"""

import math

import FreeCAD as App

from . import thread, thread_core, thread_pull
from . import thread_tables as tables

IN_LINE = 1e-3  # how far (radians, and mm per mm of pitch) two axes in line may be off


def width(corners, radius):
    """(lower z, upper z) of a groove at `radius` (its flanks are straight lines)."""
    (r0, low0), (r1, low1), (_r, up1), (_s, up0) = corners
    t = (radius - r0) / (r1 - r0)
    return low0 + (low1 - low0) * t, up0 + (up1 - up0) * t


def play(outside, inside):
    """(flank, crest, reach) between a thread on a shaft and one in a hole of the same pitch, each
    in the middle of the other, mm: the room on each flank along its normal (negative: too
    tight), the least room between a crest and the root across from it, and how deep the ridges
    reach into each other. outside / inside: anything with corners, crest and pitch."""
    pitch = outside.pitch
    roots = min(r for r, _z in outside.corners), max(r for r, _z in inside.corners)
    low, high = inside.crest, outside.crest
    crest = min(roots[1] - high, low - roots[0])
    reach = high - low
    free = []
    for radius in (low, high) if reach > 0 else ((low + high) / 2.0,):
        a, b = width(outside.corners, radius), width(inside.corners, radius)
        free.append((b[1] - b[0]) - (pitch - (a[1] - a[0])))
    (r0, z0), (r1, z1) = outside.corners[0], outside.corners[1]
    square = 1.0 / math.hypot(1.0, (z1 - z0) / (r1 - r0))
    return min(free) / 2.0 * square, crest, reach


class _Profile:
    def __init__(self, corners, crest, pitch):
        self.corners, self.crest, self.pitch = corners, crest, pitch


def standard_play(step):
    """[(inside?, class of the other part, room on each flank)] of a modeled Thread step's
    threads with a standard part (the usual class, its faces not moved) screwed on."""
    designation = tables.find(step.Standard or "iso", thread.computed(step).get("designation", ""))
    found = []
    for lay in thread.layouts(step):
        if lay.grow or designation is None:
            continue
        other = not lay.internal
        name = tables.default_class(designation.standard, other)
        zone = tables.class_zone(designation, name, other)
        major, crest = thread_core.class_radii(designation.diameter, other, zone)
        corners = thread_core.groove(major, designation.pitch, other, designation.form)
        mate = _Profile(corners, crest, designation.pitch)
        room = play(mate, lay)[0] if lay.internal else play(lay, mate)[0]
        found.append((lay.internal, name, room))
    return found


def threads_of(body):
    """[(Thread step, Layout in design coordinates)] of the modeled threads of a body."""
    tip = getattr(body, "Tip", None)
    if tip is None:
        return []
    found, frame = [], body.getGlobalPlacement()
    for step, place in thread_pull._modeled(tip):
        for lay in thread.layouts(step):
            if lay.grow:
                continue
            moved = lay.place if place is None else place.multiply(lay.place)
            lay.place = frame.multiply(moved)
            found.append((step, lay))
    return found


def axis_of(lay):
    return lay.place.Rotation.multVec(App.Vector(0, 0, 1))


class Mate:
    """A thread on a shaft and the one in a hole it goes with. first / second: the Thread steps
    of the two bodies in the order asked; why: what keeps them apart ("" for a pair that screws
    together); flank, crest, reach: play(). turn: degrees the second body has to turn about
    `axis` through `at` (0 to 360, counterclockwise seen against the axis) for the threads to
    mesh, None when they are not in line; slides: the same as a way along the axis, mm; meshes:
    they do as they stand."""

    def __init__(self, first, second, outside, inside):
        self.first, self.second = first, second
        self.outside, self.inside = outside, inside
        self.flank, self.crest, self.reach = (0.0, 0.0, 0.0)
        self.turn = self.slides = None
        self.meshes = False
        self.at, self.axis = outside.place.Base, axis_of(outside)
        self.why = self._why_not()
        self.apart = self._apart()
        if not self.why and self.apart == 0.0:
            self._mesh()

    def _why_not(self):
        a, b = self.outside, self.inside
        if a.left != b.left:
            return "one is a left-hand thread and the other a right-hand one"  # no-tr
        if abs(a.pitch - b.pitch) > 1e-6:
            return "their pitches differ (%.4g and %.4g mm)" % (a.pitch, b.pitch)  # no-tr
        self.flank, self.crest, self.reach = play(a, b)
        if self.reach <= 0:
            return "the shaft is too thin to hold in the hole's thread"  # no-tr
        if self.flank < -1e-6 or self.crest < -1e-6:
            return "too tight, by %.2f mm on each %s" % (  # no-tr
                (-self.flank, "flank") if self.flank < self.crest else (-self.crest, "crest")
            )
        return ""

    def _apart(self):
        """How far the second thread's axis lies beside the first's, mm; None: at an angle."""
        way, other = self.axis, axis_of(self.inside)
        if way.cross(other).Length > IN_LINE:
            return None
        beside = self.inside.place.Base - self.at
        off = (beside - way * beside.dot(way)).Length
        return 0.0 if off <= max(self.flank, IN_LINE * self.outside.pitch) else off

    @property
    def engaged(self):
        """How long the threads lie side by side as they stand, mm (0: one above the other)."""
        back = self.outside.place.inverse()
        ends = [
            back.multVec(self.inside.place.multVec(App.Vector(0, 0, z))).z
            for z in (0.0, self.inside.length)
        ]
        return max(0.0, min(max(ends), self.outside.length) - max(min(ends), 0.0))

    def _phases(self, lay, radius):
        """The two flanks of `lay`'s groove at `radius`, as heights of the shaft's thread frame
        carried back to angle 0."""
        own, out = self.outside, []
        for z in width(lay.corners, radius):
            at = own.place.inverse().multVec(lay.place.multVec(App.Vector(radius, 0, z)))
            turn = (-1.0 if own.left else 1.0) * math.atan2(at.y, at.x) / (2.0 * math.pi)
            out.append(at.z - own.pitch * turn)
        return sorted(out)

    def _mesh(self):
        own, pitch = self.outside, self.outside.pitch
        radius = (self.inside.crest + own.crest) / 2.0
        low, high = self._phases(self.inside, radius)
        ridge = (sum(width(own.corners, radius)) + pitch) / 2.0
        off = (low + high) / 2.0 - ridge
        off -= pitch * round(off / pitch)  # how much too high the hole's groove is
        # room along the axis on each side of the ridge when it is in the middle
        lower, upper = width(self.inside.corners, radius)
        a, b = width(own.corners, radius)
        room = ((upper - lower) - (pitch - (b - a))) / 2.0
        self.meshes = abs(off) <= room + 1e-9
        hand = -1.0 if own.left else 1.0
        turn = 360.0 * off / (pitch * hand)
        slides = -off
        if not self._second_is_inside():
            turn, slides = -turn, -slides
        # told about the axis the way X, Y or Z runs
        if max(self.axis, key=abs) < 0:
            self.axis, turn, slides = self.axis * -1.0, -turn, -slides
        self.turn, self.slides = turn % 360.0, slides

    def _second_is_inside(self):
        return self.second[1] is self.inside

    def placement(self):
        """What turning the second body to the right angle does to it."""
        return App.Placement(
            App.Vector(), App.Rotation(self.axis, 0.0 if self.meshes else self.turn), self.at
        )

    def size(self):
        return self.first[0].Designation.split(" ")[0]


def of(first, second):
    """The Mate of two bodies: of their threads, the pair (one outside, one inside) nearest in
    size, one that fits before one that does not. None when no two of them are meant for each
    other."""
    best = None
    for a in threads_of(first):
        for b in threads_of(second):
            if a[1].internal == b[1].internal:
                continue
            outside, inside = (b[1], a[1]) if a[1].internal else (a[1], b[1])
            if abs(outside.major - inside.major) > max(outside.pitch, inside.pitch):
                continue
            mate = Mate(a, b, outside, inside)
            rank = (bool(mate.why), mate.apart != 0.0, abs(outside.major - inside.major))
            if best is None or rank < best[0]:
                best = (rank, mate)
    return best[1] if best else None
