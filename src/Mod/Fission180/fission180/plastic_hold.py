# SPDX-License-Identifier: LGPL-2.1-or-later
"""A PLASTIC dialog's values held at their limits (Luca's rule, value_limits): a number typed,
or an arrow dragged, past what the step takes stops at the largest (or smallest) value that
fits, and the note under the dialog's message says so ("5 mm does not fit: limited to 2.99
mm", "Largest that fits here: 2.99 mm"). A value is refused, with the reason, only when no
value of it fits (the value before the edit does not fit either).

The dialog gives, for each edit, `fits(value)`: whether the step takes that value with the
dialog's other values as they are. It must be quick (the checks between the dialog's own
values, and the part's geometry without the final booleans: the Boss's side_shapes, the
Snap Fit's validate): the limit is found by value_limits.search, a few dozen calls. Used by
the Boss and the Snap Fit (bug hunt round 2, 2026-12-18); the Lip and the Rest hold their
widths and thickness the same way with their own checks."""

from . import value_limits, warn
from .i18n import tfmt


class Holder:
    """One dialog's held values: hold() per edit, the note in `label` (value_limits.
    note_label), a typed number shown as the held value once its box is left (ShowWhenLeft).
    Limits found are kept for the inputs they were found for (`context`): a drag that goes on
    past the limit stops there without searching again."""

    def __init__(self, label):
        self.label = label
        self.shower = value_limits.ShowWhenLeft()
        self._found = {}  # (key, context, side) -> limit

    def clear(self):
        value_limits.show_note(self.label, "")

    def show_now(self):
        """OK while a held number is still being typed: its box shows the value used."""
        self.shower.show_now()

    def hold(
        self, key, value, before, fits, how, field=None, unit="mm", name="", context="",
        budget=value_limits.BUDGET,
    ):
        """The value to use for `key`: `value` when it fits; else the limit between `before`
        (the value before the edit, when it fits) and `value`, with the note; `value` itself
        when nothing between them fits (the dialog's refusal says why). `how`: "typed" or
        "dragged". `name`: what the note calls the value when the dialog has several
        ("Hole Diameter"). `budget`: seconds the search may take when `fits` builds (the
        limit is then "about" it). Never raises."""
        try:
            value = float(value)
            if fits(value):
                self.clear()
                return value
            if before is None or not fits(float(before)):
                return value
            before = float(before)
            side = "hi" if value > before else "lo"
            step = value_limits.step_for(unit)
            memo = (key, context, side)
            limit = self._found.get(memo)
            exact = True
            if limit is None or (value - limit) * (1 if side == "hi" else -1) < 0:
                limit, exact = value_limits.search(fits, before, value, step, budget=budget)
                if limit is None or abs(limit) < 0.5 * step:
                    # nothing fits but none at all (a radius 0 on a drafted counterbore): the
                    # refusal says why, which "limited to 0 mm" would not
                    return value
                self._found[memo] = limit
            if how == "typed":
                note = value_limits.note_typed(value, limit, unit, step, rough=not exact)
                if field is not None:
                    value_limits.show_held(self.shower, key, field, value, limit)
            else:
                note = value_limits.note_reached(limit, side, unit, step, rough=not exact)
            if name:
                note = tfmt("{name}: {note}", name=name, note=note)
            value_limits.show_note(self.label, note)
            return limit
        except Exception as exc:
            warn("plastic value limit: %s" % exc)
            return value
