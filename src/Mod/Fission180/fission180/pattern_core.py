# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the copies of Fusion's Rectangular and Circular Pattern go: pure Python (no
FreeCAD), unit tested (Fission180Tests/unit/test_pattern_core.py).

Fusion's fields, per direction of a rectangular pattern:
  Quantity        how many instances, the original included (1 = only the original)
  Distance        Extent: from the original to the last instance;
                  Spacing: from one instance to the next.
                  A negative distance goes the other way.
  Direction Type  One Direction: the instances go one way from the original;
                  Symmetric: the same instances on the other side of it too (the original
                  is shared, so a quantity of 3 gives 5 instances in a row).
Circular pattern:
  Full       Quantity instances evenly around the whole circle
  Angle      Quantity instances from the original to Total Angle (360 = Full)
  Symmetric  the Angle pattern on both sides of the original
"""

from .i18n import known_text, tr

FULL_TURN = 360.0  # the most a Total Angle can be (a parameter that gives more: this)

SENTINEL = -1.0  # FreeCAD's pattern features read a spacing of exactly -1 as "use Offset"
NUDGE = 1e-9  # mm or degrees: far below the kernel's tolerance (1e-7 mm)
MAX_INSTANCES = 2500  # 50 x 50 holes take ~20 s to build; a typo like "n*1000" must not
# freeze Fission 180 for many minutes


class PatternError(ValueError):
    """A value Fusion's dialog would refuse; the text says what to change."""


def step_of(quantity, distance, distribution):
    """Distance between neighbouring instances along one direction (signed)."""
    quantity = int(quantity)
    if quantity <= 1:
        return 0.0
    if distribution == "spacing":
        return float(distance)
    return float(distance) / (quantity - 1)


def check_distance(quantity, distance):
    """Refuse a distance of 0, which puts every copy on the original."""
    if int(quantity) > 1 and abs(float(distance)) < 1e-9:
        raise PatternError(tr("The distance must not be 0."))


def linear_offsets(quantity, distance, distribution="extent", direction_type="one"):
    """Signed offsets of the instances from the original, the original (0) first."""
    quantity = int(quantity)
    if quantity < 1:
        raise PatternError(tr("The quantity must be at least 1."))
    step = step_of(quantity, distance, distribution)
    offsets = [step * k for k in range(quantity)]
    if direction_type == "symmetric":
        offsets += [-step * k for k in range(quantity - 1, 0, -1)]
    return offsets


def circular_angles(quantity, angle=360.0, kind="full"):
    """Angles (degrees) of the instances, the original (0) first."""
    quantity = int(quantity)
    if quantity < 1:
        raise PatternError(tr("The quantity must be at least 1."))
    if quantity == 1:
        return [0.0]
    angle = max(-FULL_TURN, min(FULL_TURN, float(angle)))
    if kind == "full" or (kind == "angle" and abs(abs(float(angle)) - 360.0) < 1e-9):
        step = 360.0 / quantity
        if kind == "angle" and float(angle) < 0:
            step = -step
    else:
        if abs(float(angle)) < 1e-9:
            raise PatternError(tr("The total angle must not be 0."))
        step = float(angle) / (quantity - 1)
    angles = [step * k for k in range(quantity)]
    if kind == "symmetric":
        angles += [-step * k for k in range(quantity - 1, 0, -1)]
    return angles


# FreeCAD's failure texts said the way a Fusion user needs them.
# (what FreeCAD says, what a person reads)
PLAIN = (
    ("Pattern length too small", tr("The distance must not be 0.")),  # no-tr
    ("Pattern angle can't be null", tr("The total angle must not be 0.")),  # no-tr
    ("At least one occurrence", tr("The quantity must be at least 1.")),  # no-tr
    (
        "Only additive and subtractive",  # no-tr
        tr("These features cannot be repeated as features. Pick their faces instead "
        "(Pattern Type: Faces)."),
    ),
    ("shape is empty", tr("There is nothing to repeat: the picked feature adds or removes nothing.")),  # no-tr
    (
        "unknown exception data",  # no-tr
        tr("The copies cannot be built here (the geometry kernel failed). Try other values."),
    ),
)
# what a size that is 0 makes of the pattern -> the dialog's fields it can be about
ZERO = {
    "The distance must not be 0.": ("distance", "distance2"),
    "The total angle must not be 0.": ("angle",),
    "The quantity must be at least 1.": ("quantity", "quantity2"),
}


def plain_failure(text):
    """Why a pattern failed, in words."""
    for needle, said in PLAIN:
        if needle.lower() in (text or "").lower():
            return said
    return known_text(text)


def zero_from(formula, names):
    """"it follows the parameter gap, which is 0 now...": what to do about a size that a
    formula made 0. `names`: the design's parameters."""
    formula = formula.strip()
    if formula in names:
        return (
            tr("It follows the parameter {formula}, which is 0 now. Give {formula} another value in Change "
            "Parameters, or edit the pattern.", formula=formula)
        )
    return (
        tr("It is worked out from {formula}, which gives 0 now. Change that in Change Parameters, or edit "
        "the pattern.", formula=formula)
    )


def walk(offsets):
    """The gaps FreeCAD's pattern features take ("Spacings": each instance is that far from
    the one before) to put instances at `offsets` (which start with the original, 0)."""
    return [b - a for a, b in zip(offsets, offsets[1:])]


def safe_walk(gaps):
    """`gaps` with any gap of exactly -1 moved by a nanometre: FreeCAD reads -1 as "use the
    Offset value"."""
    return [g - NUDGE if g == SENTINEL else g for g in gaps]


def symmetric_walk_terms(quantity):
    """Multipliers of the step for the symmetric walk 0, s, 2s, .. (n-1)s, -(n-1)s, .. -s."""
    quantity = int(quantity)
    if quantity <= 1:
        return []
    return [1] * (quantity - 1) + [-(2 * quantity - 2)] + [1] * (quantity - 2)


def instance_count(quantity, direction_type="one"):
    quantity = max(1, int(quantity))
    return 2 * quantity - 1 if direction_type == "symmetric" else quantity


def check_total(total):
    """Refuse a pattern with more instances than Fission 180 makes at once."""
    if int(total) > MAX_INSTANCES:
        raise PatternError(
            tr("{total} instances is too many for one pattern (at most {most}).", total=int(total), most=MAX_INSTANCES)
        )


def second_quantity(quantity, quantity2, kept=False):
    """Quantity 2 once a second direction is picked by hand. Fusion's default there is not
    documented (it is not in the research notes either): Fission 180 gives Direction 2
    Direction 1's quantity, so the grid comes out square and the pick shows at once,
    while Quantity 2 is still the 1 it starts with and was not set by the user (`kept`: typed
    or a formula). At least 2. None: leave it as it is. (The caller keeps the total under
    MAX_INSTANCES: 2 when this would make too many.)"""
    if kept or int(quantity2) != 1:
        return None
    return max(2, int(quantity))


def _places(quantity, direction_type):
    """The instances along one direction in linear_offsets' order, counted from the original
    (the other way: minus)."""
    quantity = max(1, int(quantity))
    back = range(-(quantity - 1), 0) if direction_type == "symmetric" else ()
    return list(range(quantity)) + list(back)


def same_copies(indices, before, now):
    """The copies left out (`indices` among the copies, the original not counted) under a pattern
    laid out as `before`, by their numbers when it is laid out as `now`: (quantity, direction type,
    quantity 2, direction type 2). A copy is the one in its row and column: left out by number
    alone, the third hole of a 3 x 2 grid became another one with 4 x 2. A copy that is no
    longer made is dropped."""
    before, now = tuple(before), tuple(now)
    if before == now:
        return sorted(int(i) for i in indices)
    rows, columns = _places(*before[:2]), _places(*before[2:])
    old = [(a, b) for a in rows for b in columns][1:]
    rows, columns = _places(*now[:2]), _places(*now[2:])
    new = {place: i for i, place in enumerate([(a, b) for a in rows for b in columns][1:])}
    kept = [old[int(i)] for i in indices if 0 <= int(i) < len(old)]
    return sorted(new[place] for place in kept if place in new)


def round_offsets(quantity, distance, total):
    """The instances' offsets round a closed path whose whole length is the Distance (Extent):
    evenly round it, like a full circle. The last one stood on the original."""
    way = -1.0 if float(distance) < 0 else 1.0
    return [way * float(total) * k / int(quantity) for k in range(int(quantity))]


def grid(offsets1, offsets2):
    """Every combination of the two directions' offsets, the original (0, 0) first."""
    return [(a, b) for a in offsets1 for b in offsets2]


def default_distance(size, quantity=2):
    """Fusion starts a pattern with copies that do not overlap the original: a little more
    than the object's size per instance (rounded to a whole millimetre)."""
    size = max(float(size), 1.0)
    per = float(int(size * 1.5 + 0.999))
    return per * max(1, int(quantity) - 1)
