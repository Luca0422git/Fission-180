# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pretend tools for the tests of calls that hang (in_a_home puts them in): rename's `name` says
what to do instead of renaming. "pretend sleep 30": a change is begun, then plain Python sleeps
(no safe point). "pretend loop 30": Python with safe points. "pretend boolean": a change is
begun, then OpenCASCADE cuts a block with N balls at once (120: about 12 s, 400: minutes)."""

import math
import os
import time

INIT = """import sys
if %r not in sys.path:
    sys.path.insert(0, %r)
from Fission180Tests.headless import pretend_tools
pretend_tools.install()
"""


def in_a_home(home):
    """A FreeCAD user folder whose programs all have these tools, also one that is started again."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    folder = os.path.join(home, "Mod", "Fission180Pretend")
    os.makedirs(folder)
    with open(os.path.join(folder, "Init.py"), "w", encoding="utf-8") as handle:
        handle.write(INIT % (root, root))


def install():
    from fission180.ai import actions, executor

    executor.actions_loaded() if hasattr(executor, "actions_loaded") else None
    table = actions.ACTIONS
    real = table["rename"]

    def rename(ctx, args):
        words = str(args.get("name") or "").split()
        if words[:1] != ["pretend"]:
            return real(ctx, args)
        amount = float(words[2])

        def work():
            half = ctx.need_doc().addObject("Part::Box", "HalfMade")
            half.Length = 1
            {"sleep": _sleep, "loop": _loop, "boolean": _boolean}[words[1]](amount)

        ctx.change(work)
        return ctx.done("Done: pretended.")

    table["rename"] = rename


def _sleep(seconds):
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(0.05)  # on purpose: a tool that hangs in Python


def _loop(seconds):
    from fission180.ai import progress

    end = time.time() + seconds
    while time.time() < end:
        progress.step("pretending", 1, 2)
        time.sleep(0.05)  # on purpose: work with safe points


def _boolean(balls):
    import FreeCAD as App
    import Part

    count, tools = int(balls), []
    for i in range(count):
        angle, far = i * 2.39996, 45 * math.sqrt(i / count)
        at = App.Vector(50 + far * math.cos(angle), 50 + far * math.sin(angle), 18 + (i % 5) * 0.37)
        tools.append(Part.makeSphere(6, at))
    Part.makeBox(100, 100, 20).cut(tools)


def allow_in_window():
    """A window for a test: AI control on, kept for the window that takes over, nobody asked."""
    import FreeCAD as App
    from fission180.ai import bridge

    bridge.ASK = lambda title, text: True
    bridge.set_allowed(True)
    App.saveParameter()
