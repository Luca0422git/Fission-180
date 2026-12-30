# SPDX-License-Identifier: LGPL-2.1-or-later
"""How fast the Quest runs Fission 180: what the headset is asked for, and when.

Nearly everything Fission does in VR happens on one thread, which waits for the processor and hardly
ever for the graphics chip (docs/fission180/quest-native/efficiency/render.md, E4-01). So when VR
starts the headset is told

- that this thread is the one its pictures wait for (it gets a higher priority than the rest);
- to run the processor as fast as it can hold ("high"),

and while Fission computes (busy.py knows: a design opened, saved or rebuilt, a long command) to
run it faster still ("boost"). Meta gives that for at most 45 seconds at a time and a fifth of the
time, so it is given back LINGER_S after the work ended: what follows in the same breath, the
picture and the browser, still has it, and ten small recomputes in a row are one boost.

The rest is in the APK's manifest: com.oculus.trade_cpu_for_gpu_amount -1 (Quest 3 and 3S: one step
more for the processor, one less for the graphics chip).

The module's calls are there on the Quest only (Fission180XR.performance, declare_thread: False
elsewhere; a module built before them has none). All of it is a wish: a headset that is hot or saves
its battery does as it likes."""

import time

LINGER_S = 0.6
THREAD_KINDS = ("main", "renderer")  # (one thread is both; a headset that keeps one kind keeps the last)


class Speed:
    def __init__(self, xr, clock=time.monotonic):
        self._ask = getattr(xr, "performance", None)
        self._declare = getattr(xr, "declare_thread", None)
        self._clock = clock
        self._working = False
        self._until = None  # when the boost is given back (None: there is none)

    def start(self):
        """VR started (on the thread that draws)."""
        if self._declare is not None:
            for kind in THREAD_KINDS:
                self._declare(kind)
        if self._ask is not None and not self._ask("cpu", "high"):
            self._ask = None  # (no such setting: not asked again at every recompute)

    def working(self, on):
        """Fission began to compute, or it is done (busy.TELL)."""
        self._working = bool(on)
        if self._ask is None:
            return
        if on and self._until is None:
            self._ask("cpu", "boost")
        if on or self._until is not None:
            self._until = self._clock() + LINGER_S

    def frame(self):
        """At every picture of the headset."""
        if self._until is not None and not self._working and self._clock() >= self._until:
            self._until = None
            self._ask("cpu", "high")
