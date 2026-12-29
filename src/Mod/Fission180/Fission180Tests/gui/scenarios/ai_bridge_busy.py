# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long AI call does not pile more work behind it (Luca's Relic design, 2026-11-13: one call
froze Fission 180 for minutes, and the calls the AI app had given up on then ran one after the
other, so it came back laggy and froze again).

Fission 180 works on one AI call at a time on its window's thread. Here a call that takes 4 s
stands in for the long one (the waits are made short: BUSY_AFTER 1 s, WAIT 2 s):
  * a call that arrives 0.3 s in waits in the queue; when its wait is over it is answered "not
    done, not run later either", and it is NOT run when the long call has finished;
  * a call that arrives 1.5 s in (the long one has run past BUSY_AFTER) is answered at once that
    Fission 180 is still working on the long call, and is not queued at all;
  * the long call (past WAIT too) is told it may still be working, as before; a call after it
    runs again;
  * a call that arrives while a design is computed waits until that is done: FreeCAD lets timers
    run in the middle, and a design closed there ended the program (2026-12-29).
Through the real bridge (http on 127.0.0.1) with the AI connector's own client.
"""

import threading
import time

import FreeCAD as App
from Fission180Tests.gui import harness as h

s = {"answers": {}, "ran": []}


def setup():
    from fission180 import preferences_ui
    from fission180.ai import bridge, bridge_core, executor

    bridge.ASK = lambda title, text: True
    preferences_ui.save({"allow_ai": True})
    h.check("AI control is on", bridge.running())
    s["saved"] = (bridge.WAIT, bridge_core.BUSY_AFTER, executor.run)
    bridge.WAIT = 2.0
    bridge_core.BUSY_AFTER = 1.0
    real = executor.run

    def run(tool, args, host, call_id=None):  # (call_id: ai-speed's Stop, wave 8)
        s["ran"].append(tool)
        if tool == "get_timeline" and not s.get("long_done"):
            s["long_done"] = True
            # a long tool call on purpose (the app under test): the window's thread is busy
            time.sleep(4.0)  # slow on purpose (the app under test)
        return real(tool, args, host, call_id)

    executor.run = run
    App.newDocument("Busy")


def _call(name, tool, delay):
    from fission180.ai import fission180_mcp

    def work():
        # input pace: when an AI app sends its call (the bridge measures how long the
        # call before it has been running: BUSY_AFTER)
        time.sleep(delay)  # input pace: the moment the call is sent
        client = fission180_mcp.BridgeClient(bridge_file(), timeout=30, retry_wait=0.01)
        s["answers"][name] = client.call_tool(tool, {})

    threading.Thread(target=work, daemon=True).start()


def bridge_file():
    from fission180.ai import bridge

    return bridge._state["file"]


def long_call_and_two_more():
    _call("long", "get_timeline", 0.0)
    _call("queued", "inspect_design", 0.3)
    _call("late", "get_design", 1.5)
    h.wait_for(lambda: len(s["answers"]) == 3, "the three answers", timeout_s=60)
    h.settle()
    long, queued, late = s["answers"]["long"], s["answers"]["queued"], s["answers"]["late"]
    h.check(  # (it ran past WAIT: its caller is told it may still be working, as before)
        "the long call is answered: still working on it",
        "still working on get_timeline" in long["text"],
        long,
    )
    h.check(
        "the queued call is answered: not done, not run later",
        queued["is_error"] and "not run later either" in queued["text"]
        and "get_timeline" in queued["text"],
        queued,
    )
    h.check(
        "the late call is answered at once: still working on the long one",
        late["is_error"] and "still working on get_timeline" in late["text"],
        late,
    )
    h.check(
        "only the long call ran (the dropped and the refused ones never did)",
        s["ran"] == ["get_timeline"],
        s["ran"],
    )


def next_call_runs():
    _call("after", "inspect_design", 0.0)
    h.wait_for(lambda: "after" in s["answers"], "the next answer", timeout_s=30)
    after = s["answers"]["after"]
    h.check("a call after the long one runs again", not after["is_error"], after)
    h.check("... and is the only other one that ran", s["ran"] == ["get_timeline", "inspect_design"], s["ran"])


class _Slow:
    """A step in whose computing the bridge's timer comes round while a call waits."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        from fission180.ai import bridge

        if "inside" in s:
            return
        s["inside"] = None
        _call("inside", "close_design", 0.0)
        end = time.monotonic() + 20.0
        while bridge._state["jobs"].empty() and time.monotonic() < end:
            time.sleep(0.01)  # input pace: until the bridge's thread has the call
        s["came"] = not bridge._state["jobs"].empty()
        bridge._pump()
        s["inside"] = (list(s["ran"]), obj.Document.Recomputing)


def call_during_a_recompute():
    doc = App.newDocument("Computed")
    _Slow(doc.addObject("App::FeaturePython", "Slow"))
    before = list(s["ran"])
    doc.recompute()
    h.check("a call came while the design was computed", s.get("came") is True, s)
    h.check("... and did not run then", s["inside"] == (before, True), s["inside"])
    h.wait_for(lambda: "inside" in s["answers"], "its answer", timeout_s=30)
    h.check("... but right after", s["ran"] == before + ["close_design"], s["ran"])


def stop():
    from fission180 import preferences_ui
    from fission180.ai import bridge, bridge_core, executor

    bridge.WAIT, bridge_core.BUSY_AFTER, executor.run = s["saved"]
    preferences_ui.save({"allow_ai": False})
    bridge.ASK = None
    h.check("AI control is off again", not bridge.running())
    h.check("no pop-up left", not h.popups(), h.popups())


h.run("ai_bridge_busy", [setup, long_call_and_two_more, next_call_runs, call_during_a_recompute, stop], paced_by="state")
