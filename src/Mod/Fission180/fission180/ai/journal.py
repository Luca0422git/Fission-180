# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an AI has done to the designs, on disk, so that the program that did it may be ended at
any moment and another one takes over (2026-12-22: a Press Pull on a modelled thread calculated
for 40 minutes, and nothing could reach the design any more).

Why this and nothing smaller. While OpenCASCADE calculates, no other Python runs in that program:
not the thread that would answer, nor one that would stop it. FreeCAD's own cancel is looked at
only between the pieces of a boolean, and one thread against one face is a single piece. So a stop
that holds in every case ends the program; and then a crash, a kill and a lost connection are the
same case: a fresh program does the finished calls again. That gives the Undo steps back too, which
a saved copy would not. Copies are taken only when doing the calls again would take long.

One folder per running program, one JSON object per line in journal.jsonl:
  {"k": "start", "pid", "front": pid of the server that started it or 0, "kind", "at"}
  {"k": "base", "copies": [{"name", "copy", "path", "label"}], "active", "n"}  the designs, saved
      ("must": the person had changed them, so no earlier row will do)
  {"k": "gap", "n"}  the person changed something and it was not saved: nothing can come back
  {"k": "begin", "n", "tool", "args", "at"}, {"k": "end", "n", "ok", "s"}  (a save's: "path",
      "label": what the design was called after it)
  {"k": "kept", "path", "copy", "n"}  a file that call n was about to replace, as it was
Pure Python, no FreeCAD: the server that only passes messages on reads it too."""

import json
import os
import re
import shutil
import tempfile
import time

from .. import os_files
from . import bridge_core
from ..i18n import tr

ENVIRONMENT = "FISSION180_AI_SESSIONS"  # where the folders are (tests)
FILE = "journal.jsonl"
OLD = 24 * 3600.0  # seconds: a folder left behind is offered no longer than this
REPLAY = 20.0  # seconds of work a new program does again at most, when a copy saves the rest
AGAIN = ("open_design", "switch_design", "save", "save_as")  # besides what changes a design


def root():
    """The folder of the sessions, only the user's own."""
    folder = os.environ.get(ENVIRONMENT)
    if not folder:
        who = str(os.getuid()) if hasattr(os, "getuid") else "me"
        folder = os.path.join(tempfile.gettempdir(), "fission180-ai-" + who)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    if hasattr(os, "getuid") and os.stat(folder).st_uid != os.getuid():
        raise OSError("%s belongs to somebody else" % folder)  # no-tr
    return folder


def new_folder():
    return tempfile.mkdtemp(prefix="session-", dir=root())


def rows(folder):
    """The rows written so far; a last line cut off by a kill is left out."""
    found = []
    try:
        with open(os.path.join(folder, FILE), "r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    found.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return found


class Journal:
    """Writes one folder's rows, each on disk before the call goes on."""

    def __init__(self, folder):
        self.folder = folder
        self.n = max([r.get("n", 0) for r in rows(folder)] or [0])

    def write(self, row):
        with open(os.path.join(self.folder, FILE), "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def start(self, pid, front, kind):
        self.write({"k": "start", "pid": pid, "front": front, "kind": kind, "at": time.time()})

    def begin(self, tool, args):
        self.n += 1
        self.write({"k": "begin", "n": self.n, "tool": tool, "args": args, "at": time.time()})
        return self.n

    def end(self, n, ok, seconds, **more):
        self.write(dict({"k": "end", "n": n, "ok": bool(ok), "s": round(seconds, 3)}, **more))

    def void(self, n):
        """Call n was stopped, though it had just finished: it is not done again."""
        self.write({"k": "void", "n": n})

    def keep(self, path):
        """Before a save over `path`: the file as it is, when an earlier call read it (that call
        may have to be done again)."""
        if not os.path.isfile(path):
            return
        wanted = os.path.realpath(path)
        for row in rows(self.folder):
            if row.get("k") == "begin" and wanted in _files(row.get("args")):
                inside = os.path.join(self.folder, "kept-%d" % self.n)
                os.makedirs(inside, exist_ok=True)
                copy = os.path.join(inside, os.path.basename(path))  # (its name names the design)
                shutil.copyfile(path, copy)
                self.write({"k": "kept", "path": wanted, "copy": copy, "n": self.n})
                return


def _files(value):
    if isinstance(value, dict):
        return [p for v in value.values() for p in _files(v)]
    if isinstance(value, list):
        return [p for v in value for p in _files(v)]
    if isinstance(value, str) and (os.path.isabs(value) or value.startswith("~")):
        return [os.path.realpath(os.path.expanduser(value))]
    return []


def matters(tool, entry):
    """Whether a call has to be done again to have the designs as they were."""
    return bool(entry.get("changes_design")) or tool in AGAIN


def plan(found, limit=REPLAY):
    """({"copies", "active"} or None, [the calls to do again], whether Undo goes back as far as
    it did) of a journal's rows: from the earliest saved copies whose calls take at most `limit` seconds."""
    ends = {r["n"]: r for r in found if r.get("k") == "end"}
    for row in found:
        if row.get("k") == "void":
            ends.pop(row["n"], None)
    kept = [r for r in found if r.get("k") == "kept"]
    calls = []
    for row in found:
        if row.get("k") != "begin" or row["n"] not in ends:
            continue  # (one that never finished is not done again)
        end = ends[row["n"]]
        # (a run of steps that stopped half way left the steps before it standing)
        if end.get("ok") or row["tool"] == "run_steps":
            calls.append(dict(end, **row))
    from_here = [r for r in found if r.get("k") == "gap" or r.get("must")][-1:]
    if from_here and (from_here[0]["k"] == "gap" or not _whole(from_here[0])):
        return None, [], False
    bases = [r for r in found if r.get("k") == "base" and _whole(r)]
    choice, rest = None, calls
    if from_here:
        bases = bases[bases.index(from_here[0]) :]
        choice, rest = bases[0], [c for c in calls if c["n"] > bases[0]["n"]]
    whole = len(rest)
    for base in bases:
        if sum(c["s"] for c in rest) <= limit:
            break
        choice, rest = base, [c for c in calls if c["n"] > base["n"]]
    rest = [dict(c, args=_as_kept(c["args"], c["n"], kept), asked=c["args"]) for c in rest]
    everything = len(rest) == whole and not (choice and choice["copies"])
    return choice, rest, everything


NO_COPIES = "opening the designs"  # no-tr: restore's stopped_at when there is nothing to start from


def not_back_text(stopped_at):
    """What did not come back of the designs, for the AI and the person."""
    if stopped_at == NO_COPIES:
        return tr(
            "The open designs did not come back: there are no whole copies of them from before "
            "that step. Look what is open now before going on."
        )
    return tr("Not everything came back: it stopped at {step}.", step=stopped_at)


def _whole(base):
    return all(os.path.isfile(c["copy"]) for c in base.get("copies") or [])


def _as_kept(value, n, kept):
    """A call's arguments with a file a later call replaced read from its copy."""
    if isinstance(value, dict):
        return {k: _as_kept(v, n, kept) for k, v in value.items()}
    if isinstance(value, list):
        return [_as_kept(v, n, kept) for v in value]
    for path in _files(value):
        for row in kept:
            if row["n"] >= n and row["path"] == path and os.path.isfile(row["copy"]):
                return row["copy"]
    return value


def unfinished(found):
    """The call that was running when the journal ends, or None."""
    done = {r["n"] for r in found if r.get("k") in ("end", "dropped")}
    left = [r for r in found if r.get("k") == "begin" and r["n"] not in done]
    return left[-1] if left else None


def running(pid):
    """Whether the program pid still runs (one that ended but was not yet cleared away by the
    system does not)."""
    try:
        with open("/proc/%d/stat" % int(pid), "r", encoding="utf-8", errors="replace") as handle:
            return handle.read().rsplit(")", 1)[1].split()[0] not in ("Z", "X")
    except OSError:
        return bridge_core.pid_alive(pid)


def left_behind():
    """The newest folder whose programs are gone though nobody closed it, with something in it to
    bring back; older ones are thrown away."""
    best = None
    try:
        names = [n for n in os.listdir(root()) if re.match(r"session-", n)]
    except OSError:
        return None
    for name in names:
        folder = os.path.join(root(), name)
        found = rows(folder)
        starts = [r for r in found if r.get("k") == "start"]
        if any(running(p) for r in starts for p in (r.get("pid"), r.get("front")) if p):
            continue
        try:
            age = time.time() - os.stat(os.path.join(folder, FILE)).st_mtime
        except OSError:
            age = OLD if starts else 0.0  # (a folder just being made has no file yet)
            if not starts:
                continue
        if age >= OLD or not plan(found)[1] and not plan(found)[0]:
            drop(folder)
        elif best is None or age < best[0]:
            best = (age, folder)
    return best[1] if best else None


def drop(folder):
    os_files.drop_folder(folder)
