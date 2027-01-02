# SPDX-License-Identifier: LGPL-2.1-or-later
"""More that can differ between configurations (track D2): a joint's limits and where it stands, the
size of a hole and of a thread, the words of a sketch's text. No Qt.

configurations.py asks here for a column whose kind is in KINDS. Each kind is read from the design and
written to it by the code of its own dialog (joints.py, hole.py, thread.py, text.py), so a row gives
what a person would get by typing it there. A cell says all there is to say: whatever row was shown
before, the same cell gives the same part.
"""

import re

from . import hole, hole_tables, joints, joints_core, parameters, parameters_core
from . import configurations_core as core
from . import configurations_original as original
from . import text, text_core, thread, thread_tables, timeline_ops, typed_number
from .i18n import tfmt, tr

Error = core.ConfigurationError
OFF = tr("Off", about="a limit that is not set")  # a limit that is not set
NEAR = 1e-5  # degrees, mm: a joint stands where the cell says


def _joint_label(obj, _names):
    return obj.Label


def _same_words(text_, words):
    return re.sub(r"\s", "", str(text_)).casefold() == re.sub(r"\s", "", str(words)).casefold()


def _picked(value, choices):
    """The entry of a list of sizes a typed or picked value means."""
    for choice in choices:
        if _same_words(value, choice):
            return choice
    near = [c for c in choices if _same_words(value, c[: len(str(value))])][:4]
    if near:
        raise Error(tr("There is no size '{size}' (there is {sizes}).", size=value, sizes=", ".join(near)))
    raise Error(tr("There is no size '{size}'.", size=value))


def _resting(obj):
    """A step or joint that is off, or after the history marker, and a joint of a part with nothing in it
    now: it says nothing."""
    if timeline_ops.is_suppressed(obj) or timeline_ops.hidden_by_marker(obj):
        return True
    parts = (joints.part1(obj), joints.part2(obj)) if joints.is_joint(obj) else ()
    return any(part is not None and original.is_off(part) for part in parts)


# -- joints ------------------------------------------------------------------------------------
_UNITS = {"angle": "angle", "slide": "length"}
_LIMIT_WORDS = {
    "angle.min": tr("Minimum Angle"),
    "angle.max": tr("Maximum Angle"),
    "angle.rest": tr("Rest Angle"),
    "slide.min": tr("Minimum Slide"),
    "slide.max": tr("Maximum Slide"),
    "slide.rest": tr("Rest Slide"),
}
_VALUE_WORDS = {"angle": tr("Angle"), "slide": tr("Slide", about="how far a joint has slid")}


class _Joint:
    """What the two columns of a joint share: sizes, in degrees or in the design's length unit."""

    size = True
    words_of = {}

    def _motions(self, joint):
        raise NotImplementedError

    def aspects(self, doc, _names):
        found = []
        for joint in joints.joints(doc):
            for path, words in self.words_of.items():
                if path.split(".")[0] in self._motions(joint):
                    aspect = {"kind": self.kind, "object": joint.Name, "path": path}
                    label = tfmt("{name}: {what}", name=joint.Label, what=words)
                    found.append({"group": joint.Label, "label": label, "aspect": dict(aspect, label=label)})
        return found

    def there(self, obj, column):
        return joints.is_joint(obj) and column["path"].split(".")[0] in self._motions(obj)

    def title(self, obj, column, _names):
        return tfmt("{name}: {what}", name=obj.Label, what=self.words_of[column["path"]])

    def measure(self, column):
        """"angle" or "length"."""
        return _UNITS[column["path"].split(".")[0]]

    def _read(self, doc, column, value):
        try:
            return parameters.read(doc, str(value), self.measure(column))
        except parameters_core.ParameterError as exc:
            raise Error(str(exc))

    def _number(self, doc, column, number):
        from . import configurations as conf

        return conf.number_text(number, conf.unit_of(doc, column))

    def _typed(self, doc, column, value):
        """(what is read, the text the cell keeps: a bare number gets its unit)."""
        from . import configurations as conf

        typed = typed_number.western(value).strip()
        if not typed:
            raise Error(tr("Type a value."))
        got = self._read(doc, column, typed)
        if got.plain and conf._BARE.match(typed):
            typed = conf.number_text(got.value, conf.unit_of(doc, column))
        return got, typed

    def choices(self, _doc, _obj, _column):
        return None


class JointLimits(_Joint):
    """A joint's Minimum, Maximum and Rest: a size, a formula, or "" (switched off)."""

    kind = "joint_limit"
    words_of = _LIMIT_WORDS

    def _motions(self, joint):
        kind = joints.fusion_type(joint)
        found = {"angle"} if kind in joints_core.ANGLE_LIMITS else set()
        return found | ({"slide"} if kind in joints_core.LENGTH_LIMITS else set())

    def live(self, doc, joint, column, kept):
        motion, key = column["path"].split(".")
        value = joints.limits(joint)[motion][key]
        if value is None:
            return ""
        formula = joints.limit_formulas(joint)[motion].get(key, "")
        if kept:
            try:
                got = self._read(doc, column, kept)
                if formula and not got.plain and got.freecad == self._read(doc, column, formula).freecad:
                    return kept
                if not formula and got.plain and abs(got.value - value) <= 1e-7 * max(1.0, abs(value)):
                    return kept
            except Error:
                pass
        return formula or self._number(doc, column, value)

    def checked(self, doc, _joint, column, value):
        typed = str(value if value is not None else "").strip()
        if typed.casefold() in ("", "off", "none"):
            return ""
        return self._typed(doc, column, typed)[1]

    def words(self, _doc, _obj, _column, value):
        return str(value) or OFF

    def apply(self, doc, items):
        """[(joint, column, value)]: every limit of a joint together (a new Minimum may lie above the
        old Maximum)."""
        by_joint = {}
        for joint, column, value in items:
            by_joint.setdefault(joint.Name, []).append((column, value))
        for name, wanted in by_joint.items():
            joint = doc.getObject(name)
            limits, formulas = joints.limits(joint), joints.limit_formulas(joint)
            for column, value in wanted:
                motion, key = column["path"].split(".")
                formulas[motion].pop(key, None)
                if value == "":
                    limits[motion][key] = None
                    continue
                got = self._read(doc, column, value)
                limits[motion][key] = got.value
                if not got.plain:
                    formulas[motion][key] = value
            for motion in self._motions(joint):
                low, high = limits[motion]["min"], limits[motion]["max"]
                if low is not None and high is not None and low > high:
                    raise Error(
                        tr(
                            "{joint}: its minimum ({low}) is more than its maximum ({high}).",
                            joint=joint.Label,
                            low="%g" % low,
                            high="%g" % high,
                        )
                    )
            only = {motion: limits[motion] for motion in self._motions(joint)}
            try:
                joints.set_limits(joint, **only)
                joints.set_limit_formulas(joint, **{motion: formulas[motion] for motion in only})
            except ValueError as exc:
                raise Error(tfmt("{name}: {error}", name=joint.Label, error=str(exc)))


class JointValue(_Joint):
    """Where a joint stands: its angle, its slide."""

    kind = "joint_value"
    words_of = _VALUE_WORDS

    def _motions(self, joint):
        return {m for m, has in (("angle", joints.has_angle), ("slide", joints.has_slide)) if has(joint)}

    def _now(self, joint, column):
        return joints.value(joint)[0 if column["path"] == "angle" else 1]

    def live(self, doc, joint, column, kept):
        if _resting(joint) or joints.lost_reference(joint):
            return None
        now = self._now(joint, column)
        if kept:
            try:
                if abs(self._read(doc, column, kept).value - now) <= NEAR:
                    return kept
            except Error:
                pass
        return self._number(doc, column, round(now, 6) + 0.0)

    def checked(self, doc, _joint, column, value):
        got, typed = self._typed(doc, column, value)
        if not got.plain:
            raise Error(tr("Where a joint stands is a number, not a formula: type {number}.", number="%g" % got.value))
        return typed

    def words(self, _doc, _obj, _column, value):
        return str(value)

    def apply(self, doc, items):
        by_joint = {}
        for joint, column, value in items:
            if not _resting(joint):
                by_joint.setdefault(joint.Name, {})[column["path"]] = self._read(doc, column, value).value
        for name, wanted in by_joint.items():
            put_joint(doc.getObject(name), wanted)


def put_joint(joint, wanted):
    """The joint goes to `wanted` ({"angle": degrees, "slide": mm}), or Error when it cannot."""
    index = {"angle": 0, "slide": 1}
    off = lambda: [m for m, v in wanted.items() if abs(joints.value(joint)[index[m]] - v) > NEAR]
    if not off():
        return
    if joints.is_locked(joint):
        raise Error(joints.locked_text(joint))
    try:
        got = joints.drive(joint, wanted.get("angle"), wanted.get("slide"))
    except ValueError as exc:
        raise Error(tfmt("{name}: {error}", name=joint.Label, error=str(exc)))
    left = off()
    if left:
        why = joints.past_limits(joint, wanted.get("angle"), wanted.get("slide"), got)
        raise Error(
            why
            or tr(
                "{joint} cannot stand at {wanted}: it stops at {reached}.",
                joint=joint.Label,
                wanted="%g" % wanted[left[0]],
                reached="%g" % joints.value(joint)[index[left[0]]],
            )
        )


# -- holes and threads -------------------------------------------------------------------------
_HEAD = re.compile(r"^(.*?)\s*;\s*head\s+([\d.]+)\s*(?:mm)?\s*x\s*([\d.]+)\s*(?:mm|deg|\u00b0)?\s*$", re.I)


class _Step:
    """What the columns of a step share."""

    size = False

    def aspects(self, doc, names):
        found = []
        for obj in doc.Objects:
            if obj.Name in names and self.there(obj, None):
                label = tfmt("{name}: {what}", name=names[obj.Name], what=self.word)
                aspect = {"kind": self.kind, "object": obj.Name, "label": label}
                found.append({"group": names[obj.Name], "label": label, "aspect": aspect})
        return found

    def title(self, obj, _column, names):
        return tfmt("{name}: {what}", name=names().get(obj.Name) or obj.Label, what=self.word)

    def words(self, _doc, _obj, _column, value):
        return str(value)

    def checked(self, doc, obj, column, value):
        return _picked(value, self.choices(doc, obj, column))


class HoleSize(_Step):
    """The size of a hole for a screw: its thread (M6x1), what goes through it (M6), its pipe thread
    (1/8 NPT). A clearance hole's head follows its fastener's table; one that was typed over stands in
    the cell too ("M6; head 12 x 6.5")."""

    kind, word = "hole_size", tr("Size", about="of a standard part or a thread: M3, M4")

    def there(self, obj, _column):
        return hole.is_hole(obj) and hole.read(obj)["tap_type"] != "simple"

    def _standard_head(self, options):
        """The head's two sizes by the fastener's table, None when it has none for this size."""
        found = hole.fastener_of(options)
        cut = hole_tables.head_cut(options["standard"], found.key, options["size"]) if found else None
        if cut is None or cut["hole_type"] != options["hole_type"]:
            return None
        return cut["diameter"], cut["depth" if options["hole_type"] == "counterbore" else "angle"]

    @staticmethod
    def _head_keys(options):
        """The names of the head's two sizes that follow the size of a hole; () when they do not (a
        plain hole, a tapped one, a head typed as a formula)."""
        keys = {
            "counterbore": ("cbore_diameter", "cbore_depth"),
            "countersink": ("csink_diameter", "csink_angle"),
        }.get(options["hole_type"], ())
        if options["tap_type"] != "clearance" or any(k in (options.get("expressions") or {}) for k in keys):
            return ()
        return keys

    @staticmethod
    def _size_words(options):
        if options["tap_type"] == "tapped":
            return options["designation"]
        if options["tap_type"] == "taper":
            return "%s %s" % (options["taper_size"], options["taper_kind"].upper())
        return ("M%s" if options["standard"] == "iso" else "%s") % options["size"]

    def live(self, _doc, obj, _column, _kept):
        options = hole.options_with_defaults(hole.read(obj))
        words = self._size_words(options)
        keys = self._head_keys(options)
        if keys:
            now, usual = [options[k] for k in keys], self._standard_head(options)
            if usual is None or any(abs(a - b) > 1e-6 for a, b in zip(now, usual)):
                words += "; head %s x %s" % tuple(parameters.number_text(n, 10) for n in now)  # no-tr (_HEAD reads it)
        return words

    def choices(self, _doc, obj, _column):
        options = hole.options_with_defaults(hole.read(obj))
        if options["tap_type"] == "taper":
            kind = options["taper_kind"]
            return ["%s %s" % (size, kind.upper()) for size in hole_tables.taper_sizes(kind)]
        sizes = thread_tables.sizes(options["standard"])
        if options["tap_type"] == "tapped":
            return [d.label for s in sizes for d in thread_tables.designations(options["standard"], s)]
        keys = self._head_keys(options)
        return [
            self._size_words(dict(options, size=s))
            for s in sizes
            if not keys or self._standard_head(dict(options, size=s)) is not None
        ]

    def _parts(self, obj, value):
        """(the size, the head typed after it or None)."""
        found = _HEAD.match(str(value))
        if found is None:
            return str(value), None
        return found.group(1), (float(found.group(2)), float(found.group(3)))

    def checked(self, doc, obj, column, value):
        size, head = self._parts(obj, value)
        options = hole.options_with_defaults(hole.read(obj))
        if head is None:
            return super().checked(doc, obj, column, size)
        if not self._head_keys(options):
            raise Error(tr("The head of this hole does not go with its size."))
        every = [self._size_words(dict(options, size=s)) for s in thread_tables.sizes(options["standard"])]
        return "%s; head %s x %s" % (  # no-tr (_HEAD reads it)
            (_picked(size, every),) + tuple(parameters.number_text(n, 10) for n in head)
        )

    def apply(self, _doc, items):
        for obj, _column, value in items:
            options = hole.options_with_defaults(hole.read(obj))
            size, head = self._parts(obj, value)
            self._set_size(options, size)
            keys = self._head_keys(options)
            if keys:
                head = head or self._standard_head(options)
                if head is None:
                    raise Error(tr("{hole}: no head is known for {size}.", hole=obj.Label, size=size))
                options.update(zip(keys, head))
            try:
                hole.apply(obj, options)
            except ValueError as exc:
                raise Error(str(exc))

    def _set_size(self, options, size):
        standard, kind = options["standard"], options["tap_type"]
        if kind == "tapped":
            found = thread_tables.find(standard, size)
            if found is None:
                raise Error(tr("There is no thread '{size}'.", size=size))
            options.update(size=found.size, designation=found.label)
            return
        every = hole_tables.taper_sizes(options["taper_kind"]) if kind == "taper" else thread_tables.sizes(standard)
        name = "taper_size" if kind == "taper" else "size"
        for one in every:
            if _same_words(self._size_words(dict(options, **{name: one})), size):
                options[name] = one
                if kind == "clearance":
                    options["designation"] = thread_tables.designations(standard, one)[0].label
                return
        raise Error(tr("There is no size '{size}'.", size=size))


class ThreadSize(_Step):
    """The size of a Thread on a face: M10x1.5."""

    kind, word = "thread_size", tr("Thread Size")

    def there(self, obj, _column):
        return thread.is_thread(obj)

    def live(self, _doc, obj, _column, _kept):
        return obj.Designation

    def choices(self, _doc, obj, _column):
        standard = obj.Standard or "iso"
        return [d.label for s in thread_tables.sizes(standard) for d in thread_tables.designations(standard, s)]

    def apply(self, _doc, items):
        for obj, _column, value in items:
            options = thread.read(obj)
            options["designation"] = value
            try:
                thread.apply(obj, None, options)
            except ValueError as exc:
                raise Error(str(exc))


# -- the words of a sketch's text --------------------------------------------------------------
class Words(_Step):
    """What a sketch's text says, as in its Text box: words, or 'Size ' + a parameter."""

    kind, word = "text", "Text"

    def there(self, obj, _column):
        return text.is_text(obj)

    def aspects(self, doc, names):
        found = []
        for obj in doc.Objects:
            sketch = text.sketch_of(obj)
            if sketch is not None:
                label = self.title(obj, None, lambda: names)
                aspect = {"kind": self.kind, "object": obj.Name, "label": label}
                found.append({"group": names.get(sketch.Name) or sketch.Label, "label": label, "aspect": aspect})
        return found

    def title(self, obj, _column, names):
        sketch = text.sketch_of(obj)
        where = names().get(sketch.Name) or sketch.Label if sketch is not None else ""
        return "%s: %s" % (where, obj.Label) if where else obj.Label

    def live(self, _doc, obj, _column, _kept):
        return obj.Text

    def choices(self, _doc, _obj, _column):
        return None

    def checked(self, doc, obj, _column, value):
        typed = str(value if value is not None else "")
        try:
            text_core.check_text(text_core.evaluate(typed, text.parameter_lookup(doc)))
        except (text_core.TextError, KeyError) as exc:
            raise Error(str(exc) if not isinstance(exc, KeyError) else tr("There is no parameter {name}.", name=exc))
        return typed

    def apply(self, _doc, items):
        for obj, _column, value in items:
            try:
                text.apply_spec(obj, dict(text.spec_of(obj), text=value))
            except ValueError as exc:
                raise Error(str(exc))
            obj.touch()


KINDS = {k.kind: k for k in (JointLimits(), JointValue(), HoleSize(), ThreadSize(), Words())}
SIZES = tuple(name for name, kind in KINDS.items() if kind.size)
FIRST = ("hole_size", "thread_size", "text")  # set with the sizes; the joints come last


def aspects(doc, names):
    """The entries of configurations.aspects for these kinds. names: {step's name: its name in the
    timeline}."""
    return [entry for kind in KINDS.values() for entry in kind.aspects(doc, names)]


def _of(doc, column):
    return KINDS[column["kind"]], doc.getObject(column["object"])


def there(doc, column):
    kind, obj = _of(doc, column)
    return obj is not None and bool(kind.there(obj, column))


def live(doc, column, kept):
    kind, obj = _of(doc, column)
    return kind.live(doc, obj, column, kept)


def checked(doc, column, value):
    kind, obj = _of(doc, column)
    return kind.checked(doc, obj, column, value)


def words(doc, column, value):
    kind, obj = _of(doc, column)
    return kind.words(doc, obj, column, value)


def choices(doc, column):
    """[(value, words)] of a cell that is picked from a list, or None."""
    kind, obj = _of(doc, column)
    found = kind.choices(doc, obj, column)
    return None if found is None else [(c, c) for c in found]


def title(doc, column, names):
    """The column's name now. names(): {step's name: its name in the timeline}."""
    kind, obj = _of(doc, column)
    return kind.title(obj, column, names) if obj is not None else column.get("label", "")


def apply_first(doc, by_kind):
    """The sizes of holes and threads and the words, before the numbers of the row. True when there
    were any (the caller recomputes)."""
    done = False
    for name in FIRST:
        items = [(doc.getObject(c["object"]), c, v) for c, v in by_kind.get(name, [])]
        if items:
            KINDS[name].apply(doc, items)
            done = True
    return done


def resting_holes(doc, table):
    """The holes with a size column whose part is switched off now."""
    names = {c["object"] for _t, c in core.places(table) if c["kind"] == "hole_size"}
    return [o for o in map(doc.getObject, names) if o is not None and hole.rests(o)]


def finish_holes(doc, resting):
    """Holes that took a size while their part was off (resting_holes before the switch): what is
    measured on the part is measured when it is there again."""
    back = [obj for obj in resting if not hole.rests(obj)]
    for obj in back:
        try:
            hole.apply(obj, hole.options_with_defaults(hole.read(obj)))
        except ValueError as exc:
            raise Error(str(exc))
        obj.touch()
    if back:
        timeline_ops.recompute_kept(doc)


def apply_joints(doc, table, by_kind):
    """The joints' limits, then where they stand: the parts have their new shape by now. A joint that
    only a limit moved goes back when the limit is gone (`table["pushed"]`): it stood at 90 degrees, a
    row with at most 45 has it at 45, and the row before has it at 90 again."""
    limits = [(doc.getObject(c["object"]), c, v) for c, v in by_kind.get("joint_limit", [])]
    values = [(doc.getObject(c["object"]), c, v) for c, v in by_kind.get("joint_value", [])]
    pushed = table.get("pushed") or {}
    if not limits and not values:
        return
    before = joints.placements(doc)
    KINDS["joint_limit"].apply(doc, limits)
    placed = {(joint.Name, column["path"]) for joint, column, _value in values}
    for joint in {joint.Name: joint for joint, _c, _v in limits}.values():
        if _resting(joint) or joints.lost_reference(joint):
            continue
        now = joints.value(joint)
        old = pushed.pop(joint.Name, None)
        if old is not None and all(abs(a - b) <= NEAR for a, b in zip(now, old["to"])):
            start = old["from"]
        else:
            start = list(now)
        wanted = joints.clamp_values(joint, *start, links=False)
        motions = {
            m: v
            for m, v in zip(("angle", "slide"), wanted)
            if v is not None and (joint.Name, m) not in placed
        }
        if motions:
            put_joint(joint, motions)
        there = list(joints.value(joint))
        if any(abs(a - b) > NEAR for a, b in zip(there, start)):
            pushed[joint.Name] = {"from": list(start), "to": there}
    KINDS["joint_value"].apply(doc, values)
    for name, motion in placed:
        pushed.pop(name, None)
    table.pop("pushed", None)
    if pushed:
        table["pushed"] = pushed
    moved = [
        part
        for part in joints.parts(doc)
        if part.Name in before and joints._plc_list(part.Placement) != before[part.Name]
    ]
    if moved:  # (a change of the design, no drag that waits to be captured)
        joints.accept_places(doc, moved)
        timeline_ops.recompute_kept(doc)
