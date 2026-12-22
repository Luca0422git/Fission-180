# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI's call that hangs inside Fission 180's window, or breaks it (2026-12-22: a Press Pull that
calculated for 40 minutes left Claude and the person with a dead program).

The window under test is a second one with its own settings: it is ended on purpose. An AI app
works in it through the real MCP server (Fission180Tests/headless/hang_check.py --window):
  * while a call calculates, another one hears of it at once, and help is given;
  * undo and a cancel end the call within 2 s, in Python and inside one long OpenCASCADE cut; the
    window that was ended for it is back with the design, the person's own step and Undo;
  * a window that is killed in the middle of a call comes back the same way.
"""

import re
import subprocess

from Fission180Tests.gui import harness as h
from Fission180Tests.headless import hang_check

s = {}


def start():
    """The AI app is a program of its own: its times are not this window's."""
    from fission180 import compat
    from fission180.ai import window_safe

    s["app"] = subprocess.Popen(
        [window_safe._python(), hang_check.__file__, "--window", window_safe._program()]
        + ["--qt", compat.QtCore.__name__.split(".")[0]],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def wait():
    h.wait_for(
        lambda: s["app"].poll() is not None,
        "the AI app is done with the second window",
        timeout_s=420,
    )
    said = s["app"].stdout.read().decode("utf-8", "replace")
    found = re.findall(r"hang (PASS|FAIL) (.*)", said)
    h.check("the AI app came to its end", len(found) >= 18 and "hang summary" in said, said[-1500:])
    for ok, what in found:
        h.check(what.split(": ")[0][:120], ok == "PASS", what)


h.run("ai_call_hangs", [start, wait], paced_by="state")
