# SPDX-License-Identifier: LGPL-2.1-or-later
"""When the recovery copy of a big design is written: FreeCAD writes it in one go, and the window stands still for that.

Pure Python (Fission180Tests/unit/test_recovery_core.py); versions_ui.Recovery asks it.

A copy is due when the interval of the settings is over since the last one (5 minutes unless changed). A small design's is
written then. A big one's looks for a moment at which nobody minds:
* some work the person had to wait for is just over, or they are in another program: taken from half the interval on;
* they have not moved the mouse, typed or changed anything for a while (not in the headset, where the view would stop
  whatever the hands do);
* LATEST seconds after it was due it comes anyway, and HELD seconds later even while a mouse button is held.
So the most that can be lost is the interval + LATEST + HELD (7 minutes with 5), the same as before these moments."""

SLOW = 0.4  # seconds: a copy that takes longer is felt
EARLY = 0.5  # of the interval
STILL = 10.0  # seconds (somebody who looked at the design for 3 got it just as they went on)
LATEST = 90.0
HELD = 30.0


def now(slow, age, due, moment=False, away=False, headset=False, still=0.0, held=False):
    """Whether to write it now. slow: it would be felt; age: the part of the interval that is over since the last one;
    due: for how many seconds it has been due, None when it is not; moment: some work they waited for is just over; away:
    another program has the front; headset: the design is shown in one; still: seconds without a move; held: a mouse
    button is down."""
    if due is None:
        return slow and age >= EARLY and (moment or (away and not headset))
    if not slow or due >= LATEST + HELD:
        return True
    if held:
        return False
    if moment or due >= LATEST:
        return True
    return not headset and (away or still >= STILL)
