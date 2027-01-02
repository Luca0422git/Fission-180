# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step's words for threads, screw holes, nut pockets, gears and snaps (spec: docs/fission180/dev/briefs/
track-g2.md, part 2). Nothing is worked out here that an ordinary command knows: the thread is Thread's (thread.py), the
hole and its head Hole's tables, the nut Fasteners' tables, the gear Gear's outline, the snap Snap Fit's hook.

The two halves of a pair stand in one place: what is cut away for a nut or a tapped hole lies where the nut or the screw
would lie. `room` makes the cut wider all round (a thread: each of its faces that much away from the other part), for parts
that are printed.
"""

import difflib
import math
import re

from .code_lang import CodeError, one_line
from .i18n import tfmt, tr

HEADS = {  # what a person writes -> hole_tables' fastener
    "flat": "countersunk", "countersunk": "countersunk", "machine": "countersunk_machine", "socket": "socket_head",
    "hex": "hex_head", "button": "button_head", "low": "low_head", "pan": "pan_head", "cheese": "cheese_head",
    "flange": "hex_flange",
}
FITS = ("close", "normal", "loose")
NUT_ROOM = 0.1  # mm all round, when the program says nothing
SNAP_ROOM = 0.1
LONGEST = 200  # turns of one thread
_THREADS = {}  # a thread is the same each time a program runs, and takes a second to make


def _size(text, what):
    """("iso" or "ansi", the size as the tables name it, the pitch or None) of "M6", "m6 x 0.75", "1/4-20 UNC", "#10"."""
    said = " ".join(text.replace("×", "x").split())
    metric = re.match(r"^M ?(\d+(?:\.\d+)?)(?: ?x ?(\d+(?:\.\d+)?))?$", said, re.I)
    if metric and len(metric.group(1)) < 9:
        size = "%g" % float(metric.group(1))
        return "iso", size, float(metric.group(2)) if metric.group(2) else None
    inch = re.match(r"^(#\d+|\d+(?: \d+/\d+|/\d+)?)(?:-(\d+))?(?: ?(UNC|UNF|UNEF))?$", said, re.I)
    if inch and (inch.group(1).startswith("#") or "/" in inch.group(1) or inch.group(2) or inch.group(3)):
        turns = int(inch.group(2)[:6]) if inch.group(2) else None
        if turns != 0:
            return "ansi", inch.group(1), 25.4 / turns if turns else None
    raise CodeError(tr('{word}: "{size}" is no thread size. Write "M4", "M6x0.75", "1/4-20" or "#10".',
                       word=what, size=said[:30]))


def _named(standard, size):
    return "M" + size if standard == "iso" else size


def _known(what, standard, size, there):
    """An error with the sizes nearest to the one that is not in the table."""
    names = [_named(standard, one) for one in there]
    near = difflib.get_close_matches(_named(standard, size), names, 4, 0.5)
    told = tr("{word}: there is no {size} here.", word=what, size=_named(standard, size))
    raise CodeError(told + " " + (tr("Near it: {sizes}.", sizes=", ".join(near)) if near
                                  else tr("There is: {sizes}.", sizes=", ".join(names[:14]))))


class Parts:
    """Mixed into code_shapes.Shapes."""

    # -- threads -------------------------------------------------------------------------------------
    def w_thread(self, size, length, inside, room, left):
        from . import thread, thread_core, thread_tables

        standard, name, pitch = _size(size, "thread")
        found = thread_tables.designations(standard, name)
        if not found:
            _known("thread", standard, name, thread_tables.sizes(standard))
        suffix = re.search(r"UN[CFE]F?$", size.strip().upper())
        fits = [d for d in found if (pitch is None or abs(d.pitch - pitch) < 1e-6)
                and (suffix is None or d.series == suffix.group())]
        if not fits:
            raise CodeError(tr("thread: {size} comes as {sizes}.",
                               size=_named(standard, name), sizes=", ".join(d.label for d in found)))
        wanted = fits[0]
        if length > LONGEST * wanted.pitch:
            raise CodeError(tr("thread: more than {turns} turns. The longest {size} here is {length}.",
                               turns=LONGEST, size=wanted.label, length=self.told(LONGEST * wanted.pitch)))
        if not 0 <= room <= wanted.pitch / 4.0:
            raise CodeError(tr("thread: room is between 0 and a quarter of the pitch ({length}).",
                               length=self.told(wanted.pitch / 4.0)))
        key = (wanted.label, round(length, 7), inside, round(room, 7), left)
        self._heavy(20 * length / wanted.pitch)
        shape = _THREADS.get(key)
        if shape is None:
            try:
                shape = self._thread(thread, thread_core, thread_tables, wanted, length, inside, room, left)
            except (thread.ThreadError, ValueError) as exc:
                raise CodeError(tr("thread: {error}", error=one_line(str(exc))))
            if len(_THREADS) > 30:
                _THREADS.clear()
            _THREADS[key] = shape
        return self._solid(shape)

    def _thread(self, thread, core, tables, wanted, length, inside, room, left):
        """The threaded rod; or, inside, what a tapped hole takes away. Its two ends are flat."""
        Part, V = self.Part, self.V
        kind = tables.default_class(wanted.standard, inside)
        zone = tables.class_zone(wanted, kind, inside)
        crest = core.class_radii(wanted.diameter, inside, zone)[1] + (room if inside else -room)
        at = thread.Cylinder.of_record({"base": (0, 0, 0), "axis": (0, 0, 1), "radius": crest, "internal": inside,
                                        "z0": 0.0, "z1": length})
        start = Part.makeCylinder(crest, length)
        if inside:
            around = wanted.diameter / 2.0 + 2.0 * wanted.pitch + 1.0
            start = Part.makeCylinder(around, length).cut(start)
        made = thread.build(start, [at], wanted, [(0.0, length)], left, True, kind, face_offset=-room, one_face=True)
        if inside:
            made = Part.makeCylinder(around, length).cut(made)
            made.rotate(V(), V(0, 0, 1), 180.0)  # (half a pitch on: the screw's ridges stand in the hole's grooves)
        if len(made.Solids) != 1 or not made.isValid():
            raise ValueError(tr("this one could not be made. Change its length a little."))
        # (measured against the formula: a boolean that lost a turn would else go by without a word)
        if not room:
            grooves = core.class_removed_volume(wanted, kind, inside, crest, length)
            by_hand = math.pi * crest * crest * length + (grooves if inside else -grooves)
            if abs(made.Solids[0].Volume - by_hand) > 0.004 * by_hand:
                raise ValueError(tr("this one came out damaged. Change its length a little."))
        return made.Solids[0]

    # -- screws and nuts -----------------------------------------------------------------------------
    def w_screw_hole(self, size, depth, head, fit):
        from . import hole_tables, thread_tables

        standard, name, _pitch = _size(size, "screw_hole")
        sizes = thread_tables.designations(standard, name)
        if not sizes:
            _known("screw_hole", standard, name, thread_tables.sizes(standard))
        fit = fit.strip().lower()
        if fit not in FITS:
            raise CodeError(tr('screw_hole: fit is "close", "normal" or "loose".'))
        across = hole_tables.clearance_diameter(standard, name, sizes[0].diameter, fit)
        shape = self.Part.makeCylinder(across / 2.0, depth)
        if not head.strip():
            return self._solid(shape)
        said = head.strip().lower().replace(" ", "_")
        kind = HEADS.get(said[:-5] if said.endswith("_head") else said, said)
        cut = hole_tables.head_cut(standard, kind, name)
        if cut is None:
            fastener = hole_tables.fastener(standard, kind)
            if fastener is None:
                raise CodeError(tr("screw_hole: the head {head} is not known. Heads: {heads}.", head=head[:30], heads=", ".join(
                    sorted(one for one, key in HEADS.items() if hole_tables.fastener(standard, key)))))
            _known(tfmt("{function} ({screw})", function="screw_hole", screw=fastener.label), standard, name, fastener.sizes())
        wide = cut["diameter"] / 2.0
        if cut["hole_type"] == "countersink":
            high = (wide - across / 2.0) / math.tan(math.radians(cut["angle"] / 2.0))
        else:
            high = cut["depth"]
        if high >= depth - 1e-6:
            raise CodeError(tr("screw_hole: the head of {size} is {head} deep, and the hole is only {depth}.",
                               size=_named(standard, name), head=self.told(high), depth=self.told(depth)))
        at = self.V(0, 0, depth - high)
        top = self.Part.makeCone(across / 2.0, wide, high, at) if cut["hole_type"] == "countersink" \
            else self.Part.makeCylinder(wide, high, at)
        return self._solid(shape.fuse(top), clean=False)

    def w_nut_pocket(self, size, depth, room):
        from . import hardware_core

        standard, name, _pitch = _size(size, "nut_pocket")
        nut = "iso4032" if standard == "iso" else "asme_nut"
        if name not in hardware_core.sizes(nut):
            _known("nut_pocket", standard, name, hardware_core.sizes(nut))
        sizes = hardware_core.dims(nut, name)
        room = NUT_ROOM if room is None else room
        if room < 0:
            raise CodeError(tr("nut_pocket: room must not be below 0."))
        return self.m_extrude(self.w_regular_polygon(6, sizes["s"] + 2.0 * room, True),
                              sizes["m"] if depth is None else depth, 0.0, 0.0, False)

    # -- gears ---------------------------------------------------------------------------------------
    def w_gear(self, teeth, module, inside, room, angle):
        from . import gear, gear_core

        if not 0.05 <= module <= 1000:
            raise CodeError(tr("gear: the module is between 0.05 and 1000 mm (it is the size of a tooth: the diameter divided "
                            "by the number of teeth)."))
        if teeth > 400:  # (said at once: working out where they come to a point took 5 s first)
            raise CodeError(tr("gear: at most 400 teeth."))
        options = {"type": "internal" if inside else "spur", "module": module, "teeth": teeth, "pressure_angle": angle,
                   "backlash": room, "hole": 0.0, "rim": 2.0 * module}
        try:
            options["fillet"] = min(0.25 * module, gear_core.max_fillet(dict(options, fillet=0.0)))
            loops = gear_core.check(options)
        except ValueError as exc:
            raise CodeError(tr("gear: {error}", error=one_line(str(exc))))
        face = self.Part.Face(gear.loop_wire(loops[1] if inside else loops[0]))
        if not face.isValid():
            raise CodeError(tr("gear: these teeth cannot be made. Use more teeth."))
        return self._flat(face)

    # -- snaps ---------------------------------------------------------------------------------------
    def w_snap(self, length, width, thick, catch, inside, room):
        from . import plastic_snap, plastic_snap_core as core

        thick = length / 6.0 if thick is None else thick
        catch = thick / 2.0 if catch is None else catch
        options = core.defaults()
        options.update(length=length, width=width, thickness=thick, tip_thickness=thick, catch_depth=catch,
                       catch_length=catch / math.tan(math.radians(30.0)) + 0.6 * thick, draft=0.0, fillet=0.0,
                       clearance=SNAP_ROOM if room is None else room)
        if options["clearance"] < 0:
            raise CodeError(tr("snap: room must not be below 0."))
        wrong = core.validate(options)
        if wrong:
            raise CodeError(tr("snap: the hook does not fit on so short an arm: its catch is {height} high. Make it "
                               "longer, or thick or catch smaller.", height=self.told(options["catch_length"])))
        axes = (self.V(1, 0, 0), self.V(0, 1, 0), self.V(0, 0, 1))
        if inside:
            return self._solid(plastic_snap.groove_tool(self.V(), axes, options))
        return self._solid(plastic_snap.hook_solid(self.V(), axes, options, 0.0, 0.0))
