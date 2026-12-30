# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI calls that hang, are stopped, or break the program, through the real MCP server without a
window (tools/fission180/fission180-cli mcp --headless): python3 hang_check.py [--out DIR]. Not
in FreeCAD: this is the AI app. The pretend tools (pretend_tools.py) sleep in Python or sit in one
long OpenCASCADE cut. Each answer is timed: 2 s is what an AI may wait for the end of a call.
On Windows: tools/fission180/windows_hang.sh (--program and --window name FreeCAD's programs)."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CLI = os.path.join(ROOT, "..", "..", "..", "tools", "fission180", "fission180-cli")
WINDOWS = os.name == "nt"
STOPS = 3.0 if WINDOWS else 2.0  # seconds (a call gets 1 s to end by itself; Windows took 2.1)
KILL = 9  # (Windows has no name for it: any number ends the program there)
LONG = "pretend boolean 300"  # minutes in one call of OpenCASCADE


class App:
    """The AI app's side: requests that may stay open while others are sent."""

    said = None  # a file for what the server says beside its answers

    def __init__(self, command, env):
        self.proc = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.said or subprocess.DEVNULL, env=env,
        )  # fmt: skip
        self.answers, self.notes, self.last = {}, [], 0
        self.changed = threading.Condition()
        threading.Thread(target=self._read, daemon=True).start()
        params = {"protocolVersion": "2025-11-25", "capabilities": {}}
        self.wait(self.send("initialize", dict(params, clientInfo={"name": "claude-code"})))

    def _read(self):
        for line in self.proc.stdout:
            message = json.loads(line)
            with self.changed:
                if "id" in message:
                    self.answers[message["id"]] = message
                else:
                    self.notes.append(message)
                self.changed.notify_all()

    def _write(self, message):
        self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def send(self, method, params):
        self.last += 1
        self._write({"jsonrpc": "2.0", "id": self.last, "method": method, "params": params})
        return self.last

    def cancel(self, ident):
        self._write(
            {
                "jsonrpc": "2.0",
                "method": "notifications/cancelled",
                "params": {"requestId": ident, "reason": "the app gave up"},
            }
        )

    def wait(self, ident, timeout=120):
        with self.changed:
            self.changed.wait_for(lambda: ident in self.answers, timeout)
            return self.answers.get(ident)

    def begin(self, tool, args=None, token=None):
        params = {"name": tool, "arguments": args or {}}
        if token is not None:
            params["_meta"] = {"progressToken": token}
        return self.send("tools/call", params)

    def text(self, ident, timeout=120):
        answer = self.wait(ident, timeout) or {}
        content = (answer.get("result") or {}).get("content") or []
        return " ".join(c.get("text", "") for c in content) or str(answer.get("error") or "")

    def call(self, tool, args=None):
        """(the answer's text, how long it took)"""
        began = time.monotonic()
        return self.text(self.begin(tool, args)), time.monotonic() - began

    def design(self, tries=10):
        """What get_design says. Called again while it is "Not finished yet", as that answer asks for: on a
        busy machine bringing the designs back into a new worker took longer than FISSION180_AI_EARLY."""
        for _ in range(tries):
            text = self.call("get_design")[0]
            if "{" in text or "Not finished yet" not in text:
                break
        return told(text)

    def pretend(self, what, token=None):
        return self.begin("rename", {"target": "Plate", "name": what}, token)


def running(pid):
    try:
        with open("/proc/%d/stat" % pid, "r", errors="replace") as handle:
            return handle.read().rsplit(")", 1)[1].split()[0] not in ("Z", "X")
    except OSError:
        return False


def programs(sessions, key):
    """The programs whose environment names `sessions` and has `key` (the worker's, a window's)."""
    if WINDOWS:
        return _written_down(sessions, key)
    found = []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open("/proc/%s/environ" % name, "rb") as handle:
                env = handle.read()
            with open("/proc/%s/cmdline" % name, "rb") as handle:
                line = handle.read().split(b"\0")
        except OSError:
            continue
        if sessions.encode() in env and key(env, line) and running(int(name)):
            found.append(int(name))
    return found


def _written_down(sessions, key):
    """The same where a program's environment cannot be read: from the journals."""
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from fission180.ai import journal

    found = set()
    for name in os.listdir(sessions):
        for row in journal.rows(os.path.join(sessions, name)):
            if row.get("k") == "start":
                found.add(row["front" if key is is_front else "pid"])
    return [pid for pid in found if pid and journal.running(pid)]


def is_worker(_env, line):
    return any(part.endswith(b"worker.py") for part in line)


def is_front(env, line):
    # (freecadcmd, or Fission180Cmd in our own builds: there no server was found to be killed)
    program = os.path.basename(line[0]).lower()
    return any(part.endswith(b"cli.py") for part in line) and program.startswith(
        (b"freecadcmd", b"fission180cmd")
    )


def told(text):
    """The numbers in an answer; an answer without any is shown."""
    if "{" not in text:
        raise ValueError("no numbers in: %s" % text)
    return json.loads(text[text.index("{") :])


def until(what, seconds=20.0):
    began = time.monotonic()
    while not what() and time.monotonic() - began < seconds:
        time.sleep(0.02)  # on purpose: looking from outside
    return time.monotonic() - began


class Check:
    def __init__(self):
        self.done, self.failed = 0, 0

    def __call__(self, ok, what):
        self.done += 1
        self.failed += not ok
        words = "[Fission 180] hang %s %s" % ("PASS" if ok else "FAIL", what)
        print(words.replace("\n", " ")[:700], flush=True)


def all_of_it(check, app, volume, gone, ends_program):
    """What holds with and without a window. volume(): the plate's; gone(): the program that ran
    the call is no more; ends_program: whether plain Python that sleeps needs that too."""
    for what in ("pretend loop 60", "pretend sleep 60", LONG):
        if what.startswith("pretend sleep") and not ends_program:
            continue
        ident = app.pretend(what)
        time.sleep(5.5)  # on purpose: a call that has run for a while
        text, took = app.call("inspect_design")
        ok = took < 1.0 and re.search(r"calculating for [567] s on 'Tag'", text)
        check(
            bool(ok) and "call undo" in text,
            "%s: another call hears of it (%.2f s): %s" % (what, took, text),
        )
        text, took = app.call("get_help", {"topic": "hole"})
        check(took < 1.0 and "Drill" in text, "... and help is given (%.2f s)" % took)
        text, took = app.call("undo")
        check(
            took < STOPS and text.startswith("Stopped rename"),
            "undo stops it (%.2f s): %s" % (took, text),
        )
        check("Nothing was changed" in app.text(ident), "... its own answer says so")
        check(volume() == 4000, "... the design is as before: %s" % volume())
    check("Undo: AI: Box" in app.call("undo")[0], "Undo goes on where it was")
    check("Redo: AI: Box" in app.call("redo")[0] and volume() == 4000, "Redo too")

    ident = app.pretend(LONG)
    time.sleep(1.5)  # on purpose: in the middle of the cut
    app.cancel(ident)
    took = until(gone())
    check(took < STOPS, "a cancelled call ends (%.2f s)" % took)
    check(volume() == 4000, "... and leaves the design as before")
    check(ident not in app.answers, "... and is not answered (MCP)")

    ident = app.pretend("pretend loop 9", token="t1")
    text = app.text(ident)
    said = [
        n["params"]["message"] for n in app.notes if n.get("method") == "notifications/progress"
    ]
    check(
        len(said) > 2 and "pretending 1 of 2" in said[-1],
        "progress says what it does: %s" % said[-1:],
    )
    check("Done: pretended" in text, "a call with progress is waited for: %s" % text)
    app.call("undo")


def kept_file(check, app, folder):
    """A design opened, changed and saved over: brought back with its own steps, once."""
    path = os.path.join(folder, "Saved plate.FCStd")
    app.call("save_as", {"path": path})
    app.call("close_design", {"design": "Saved plate"})
    app.call("open_design", {"path": path})
    top = {"normal": [0, 0, 1], "count": 1}
    hole = {"face": top, "at": [10, 10, 5], "diameter": 4, "through_all": True}
    app.call("hole", hole)
    app.call("save")
    app.call("hole", dict(hole, at=[30, 10, 5]))
    was = os.stat(path).st_mtime_ns
    return path, was


def headless(check, program=None):
    folder = tempfile.mkdtemp(prefix="fission180-hang-")
    sessions = os.path.join(folder, "sessions")
    os.makedirs(sessions)
    env = dict(
        os.environ,
        FISSION180_AI_SESSIONS=sessions,
        FISSION180_TEST_TOOLS="Fission180Tests.headless.pretend_tools",
        FISSION180_AI_NAMES="off",
        FISSION180_AI_EARLY="12",
    )
    command = [CLI, "mcp", "--headless"]
    if program:  # (what fission180-cli does)
        given = os.path.join(folder, "arguments")
        with open(given, "wb") as handle:
            handle.write(b"mcp\0--headless\0")
        env["FISSION180_CLI_ARGFILE"] = given
        command = [program, os.path.join(ROOT, "fission180", "ai", "cli.py")]
    app = App(command, env)

    def bodies():
        return app.design()["bodies"]

    def volume():
        return round(bodies()[0]["volume_mm3"], 2)

    def gone():
        were = set(programs(sessions, is_worker))
        return lambda: not were & set(programs(sessions, is_worker))

    app.call("new_design", {"name": "Tag"})
    size = {"kind": "box", "length": 40, "width": 20, "height": 5, "name": "Plate"}
    app.call("primitive", size)
    all_of_it(check, app, volume, gone, True)

    path, was = kept_file(check, app, folder)
    holed = volume()
    app.pretend(LONG)
    time.sleep(1.5)  # on purpose: in the middle of the cut
    for pid in programs(sessions, is_worker):
        os.kill(pid, KILL)
    text = app.text(app.last)
    check("broke down while it ran rename" in text, "a killed program is told: %s" % text)
    check(volume() == holed, "... the opened design has both holes, once each: %s" % volume())
    check(os.stat(path).st_mtime_ns == was, "... and its file was not written again")

    began = time.monotonic()
    text = app.text(app.pretend("pretend sleep 15"))
    took = time.monotonic() - began
    ok = 11 < took < 13 and "Not finished yet: rename" in text
    check(ok, "a long call is answered before the app gives up (%.1f s): %s" % (took, text))
    text, took = app.call("rename", {"target": "Plate", "name": "pretend sleep 15"})
    check("Done: pretended" in text and took < 6, "asked again it gives its result (%.1f s)" % took)
    app.call("undo")

    steps = [
        {"tool": "primitive", "args": dict(size, kind="box", x=100, name="Second")},
        {"tool": "rename", "args": {"target": "Second", "name": "pretend loop 60"}},
    ]
    app.begin("run_steps", {"steps": steps})
    time.sleep(3)  # on purpose: the first step is done, the second runs
    app.call("undo")
    check(len(bodies()) == 1 and volume() == holed, "a stopped run of steps leaves none of them")

    app.pretend(LONG)
    time.sleep(1.5)  # on purpose: in the middle of the cut
    end = gone()
    for pid in programs(sessions, is_front):
        os.kill(pid, KILL)
    took = until(end)
    check(took < 2.0, "the server killed: what calculates ends with it (%.2f s)" % took)
    app = App(command, dict(env, FISSION180_AI_EARLY=""))
    text = app.call("inspect_design")[0]
    ok = "cut off while rename ran" in text and volume() == holed
    check(ok, "the next session has the design again: %s" % text)
    app.pretend(LONG)
    time.sleep(1.5)  # on purpose: in the middle of the cut
    end = gone()
    app.proc.stdin.close()
    took = until(end)
    check(took < 2.0, "the connection closed: the call ends (%.2f s)" % took)
    app.proc.wait(20)
    check(os.listdir(sessions) == [], "nothing is left behind: %s" % os.listdir(sessions))


START = """
import os
from {qt} import QtCore
def go():
    from Fission180Tests.headless import pretend_tools
    pretend_tools.allow_in_window()
def by_hand():  # what the person does between two calls
    if os.path.exists({flag!r}):
        import FreeCAD as App
        doc = App.ActiveDocument
        doc.openTransaction("By hand")
        doc.addObject("Part::Box", "ByHand")
        doc.commitTransaction()
        doc.recompute()
        os.remove({flag!r})
QtCore.QTimer.singleShot(1000, go)
timer = QtCore.QTimer()
timer.timeout.connect(by_hand)
timer.start(200)
"""


# A little add-on of its own in the profile, so that a window started again has it too: GitHub's
# Windows machines have no graphics card, and FreeCAD's "Invalid OpenGL Version" box waited there
# for an answer (every call: "a window is waiting for an answer"). Any other box is only named.
GREETING = """
from {qt} import QtCore
def greeting(named=set()):
    from {qt} import QtWidgets  # (here: FreeCAD runs this file so that functions see no imports)
    try:
        box = QtWidgets.QApplication.activeModalWidget()
        if box is None:
            return
        said = " ".join([box.windowTitle(), getattr(box, "text", str)()])
        if said not in named:
            named.add(said)
            with open({seen!r}, "a", encoding="utf-8") as handle:
                handle.write(said.replace(chr(10), " ") + chr(10))
        if "OpenGL" in said:
            box.accept()
    except Exception:
        pass
greeting.timer = QtCore.QTimer()
greeting.timer.timeout.connect(greeting)
greeting.timer.start(200)
"""


def in_a_window(check, program, qt):
    """The same in Fission 180's window: one of its own, that may be ended."""
    folder = tempfile.mkdtemp(prefix="fission180-hang-")
    home, sessions = os.path.join(folder, "home"), os.path.join(folder, "sessions")
    flag, macro = os.path.join(folder, "by-hand"), os.path.join(folder, "start.py")
    os.makedirs(os.path.join(home, "Mod"))
    os.makedirs(sessions)
    if WINDOWS:
        shutil.copytree(ROOT, os.path.join(home, "Mod", "Fission180"))
    else:
        os.symlink(ROOT, os.path.join(home, "Mod", "Fission180"))
    with open(macro, "w", encoding="utf-8") as handle:
        handle.write(START.format(qt=qt, flag=flag))
    seen = os.path.join(folder, "boxes.txt")
    os.makedirs(os.path.join(home, "Mod", "HangCheck"))
    with open(os.path.join(home, "Mod", "HangCheck", "InitGui.py"), "w") as handle:
        handle.write(GREETING.format(qt=qt, seen=seen))
    env = {k: v for k, v in os.environ.items() if not k.startswith("FISSION180_SCENARIO")}
    env.update(
        FREECAD_USER_HOME=home,
        FISSION180_AI_SESSIONS=sessions,
        FISSION180_TEST_TOOLS="Fission180Tests.headless.pretend_tools",
        FISSION180_AI_NAMES="off",
        FISSION180_NO_INTERNET="1",
    )
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    subprocess.Popen([program, macro], env=env, start_new_session=True, **quiet)

    def bridge():
        for here, _dirs, files in os.walk(home):
            if "bridge.json" in files:
                return os.path.join(here, "bridge.json")
        return None

    until(bridge, 240 if WINDOWS else 90)
    check(bridge(), "the second window is up, with AI control")
    server = os.path.join(ROOT, "fission180", "ai", "fission180_mcp.py")
    app = App([sys.executable, server, "--bridge-file", bridge()], env)
    try:
        _window_calls(check, app, sessions, flag)
    finally:
        if os.path.exists(seen):
            with open(seen, encoding="utf-8") as handle:
                print("[Fission 180] hang: boxes that came up: %s" % handle.read()[:600])


def _window_calls(check, app, sessions, flag):
    def is_window(_env, line):
        return os.path.basename(line[0]) in (b"freecad", b"fission180", b"Fission180")

    def windows():
        return programs(sessions, is_window)

    def volume():
        return round(app.design()["bodies"][0]["volume_mm3"], 2)

    def gone():
        were = set(windows())
        return lambda: not were & set(windows())

    app.call("new_design", {"name": "Tag"})
    # (before the AI's own step: only the window started here has this hand in it)
    open(flag, "w").close()
    until(lambda: not os.path.exists(flag))
    app.call("primitive", {"kind": "box", "length": 40, "width": 20, "height": 5, "name": "Plate"})
    all_of_it(check, app, volume, gone, False)

    ident = app.pretend(LONG)
    time.sleep(2)  # on purpose: in the middle of the cut
    for pid in windows():
        os.kill(pid, KILL)
    text = app.text(ident)
    check("ended by itself while an AI did rename" in text, "a killed window is told: %s" % text)
    text = app.call("get_timeline")[0]
    check(
        "ByHand" in text and volume() == 4000, "... and is back, the person's step too: %s" % text
    )
    ident = app.pretend(LONG)
    time.sleep(2)  # on purpose: in the middle of the cut
    for at, _dirs, files in os.walk(sessions):
        for name in [n for n in files if n.endswith(".FCStd")]:
            os.remove(os.path.join(at, name))
    for pid in windows():
        os.kill(pid, KILL)
    text = app.text(ident)
    check("designs did not come back" in text, "copies that are gone: it is said: %s" % text)
    found = app.call("get_design")[0]
    check("Plate" not in found, "... and it is so: %s" % found)
    app.call("new_design", {"name": "Next"})
    app.call("primitive", {"kind": "box", "length": 10, "width": 10, "height": 10})
    check(volume() == 1000, "... and the AI goes on in that window")
    app.proc.stdin.close()
    app.proc.wait(20)
    for pid in windows():
        os.kill(pid, KILL)
    until(lambda: not os.listdir(sessions))
    check(os.listdir(sessions) == [], "nothing is left behind: %s" % os.listdir(sessions))


def _picture(path):
    """What the screen shows (a question nobody answers, a window that did not come)."""
    try:
        from PIL import ImageGrab

        ImageGrab.grab().save(path)
    except Exception as exc:
        print("no picture of the screen: %s" % exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out")
    parser.add_argument("--window", help="Fission 180's program: check with its window")
    parser.add_argument("--qt", default="PySide6")
    parser.add_argument("--program", help="FreeCAD's command-line program, without --window")
    options = parser.parse_args()
    check = Check()
    if options.out:
        os.makedirs(options.out, exist_ok=True)
        name = "hang-window.log" if options.window else "hang-headless.log"
        App.said = open(os.path.join(options.out, name), "wb")
    try:
        if options.window:
            in_a_window(check, options.window, options.qt)
        else:
            headless(check, options.program)
    except Exception as exc:
        check(False, "the check itself stopped: %r" % exc)
    if check.failed and options.out and WINDOWS:
        _picture(os.path.join(options.out, "hang-screen.png"))
    print("[Fission 180] hang summary: %d checks, %d failed" % (check.done, check.failed))
    return 1 if check.failed else 0


if __name__ == "__main__":
    sys.exit(main())
