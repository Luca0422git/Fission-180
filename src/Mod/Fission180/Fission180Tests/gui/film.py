# SPDX-License-Identifier: LGPL-2.1-or-later
"""A playing joint animation watched frame by frame, on a clock the test drives.

By real time (1.8 seconds a cycle) a slow machine drew three or four frames of a cycle, and a
check that the part moves, or how far, had too few to go by. Here every frame the animation
draws is the next of FRAMES in its cycle, however long the machine takes for it.

The clock stands still while a frame is drawn, and the test looks at each one as soon as it is
there (`seen`). The clock used to go on whenever it was read, which the animation does several times
a frame, and the test looked when its own turn came: of a cycle's 8 frames it saw 4 on a busy
machine, and "watched the animation" failed (joints_drive, 2026-12-29)."""

import time

FRAMES = 12  # a cycle's quarters, where a motion turns round, are among them


class Film:
    def __init__(self, cycles=1.0, seen=None):
        """`seen`: called after each frame, with the parts where that frame put them."""
        from fission180 import joints_ui

        self.length = cycles * joints_ui.ANIMATION_SECONDS
        self.step = joints_ui.ANIMATION_SECONDS / FRAMES
        self.played = 0.0  # seconds on the animation's clock since it is watched
        self.drawn = -1.0  # ... at the last frame that was drawn
        self.animator = None
        self.seen = seen

    def follow(self, animator):
        """Take over the clock of the animation (a joints_ui.Animator; again: nothing)."""
        if animator is self.animator:
            return
        self.animator = animator
        begin = animator.started
        animator.clock = lambda: begin + self.played
        # (after the animation's own turn: it was joined to the timer first)
        animator.timer.timeout.connect(self._frame)

    def _frame(self):
        from fission180 import contact_progress

        if self.animator is None or not self.animator.running or contact_progress.busy():
            return
        if self.seen is not None:
            self.seen()
        self.drawn = self.played
        self.played += self.step

    def over(self):
        return self.drawn >= self.length - 1e-9

    def let_go(self):
        """The animation plays on by real time, from where it is."""
        animator, self.animator = self.animator, None
        if animator is not None:
            animator.timer.timeout.disconnect(self._frame)
            animator.started = time.perf_counter() - self.played
            animator.clock = time.perf_counter
