# SPDX-License-Identifier: LGPL-2.1-or-later
"""A playing joint animation watched frame by frame, on a clock the test drives.

By real time (1.8 seconds a cycle) a slow machine drew three or four frames of a cycle, and a
check that the part moves, or how far, had too few to go by. Here every frame the animation
draws is the next of FRAMES in its cycle, however long the machine takes for it."""

import time

FRAMES = 24  # a cycle's quarters, where a motion turns round, are among them


class Film:
    def __init__(self, cycles=1.0):
        from fission180 import joints_ui

        self.length = cycles * joints_ui.ANIMATION_SECONDS
        self.step = joints_ui.ANIMATION_SECONDS / FRAMES
        self.played = 0.0  # seconds on the animation's clock since it is watched
        self.animator = None

    def follow(self, animator):
        """Take over the clock of the animation (a joints_ui.Animator; again: nothing)."""
        if animator is self.animator:
            return
        self.animator = animator
        begin = animator.started

        def clock():
            self.played += self.step
            return begin + self.played

        animator.clock = clock

    def over(self):
        return self.played >= self.length

    def let_go(self):
        """The animation plays on by real time, from where it is."""
        animator = self.animator
        if animator is not None:
            animator.started = time.perf_counter() - self.played
            animator.clock = time.perf_counter
