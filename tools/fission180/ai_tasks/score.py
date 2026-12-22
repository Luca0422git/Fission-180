# SPDX-License-Identifier: LGPL-2.1-or-later
"""The table of ../ai_try.py: what each session read, called and made."""

import json
import os
import shutil
import subprocess
import sys
import tempfile

import ai_try as program

PICTURE = 750.0  # pixels a token of a picture stands for (Anthropic's vision page)


def freecad(script):
    """Runs Python in FreeCAD without its window, with this checkout's Fission 180; its exit
    status and output."""
    folder = program.freecad_folder()
    root = os.path.join(folder, "squashfs-root")
    command = [os.path.join(root, "AppRun"), "freecadcmd"]
    if not os.path.exists(command[0]):
        found = shutil.which("freecadcmd") or shutil.which("fission180cmd")
        if not found:
            raise program.Problem("FreeCAD was not found: set FISSION180_FREECAD")
        command = [found]
    with tempfile.TemporaryDirectory(prefix="ai-try-") as profile:
        os.makedirs(os.path.join(profile, "Mod"))
        module = os.path.join(program.REPO, "src", "Mod", "Fission180")
        os.symlink(module, os.path.join(profile, "Mod", "Fission180"))
        env = program.environment(FREECAD_USER_HOME=profile, FISSION180_AI_NAMES="off")
        start = "import sys; sys.path[:0] = [%r, %r]\n" % (program.HERE, module)
        done = subprocess.run(
            command + ["-c", start + script], env=env, capture_output=True, text=True
        )
    return done.returncode, done.stdout + done.stderr


def check(folders):
    """Runs the hidden checks of the ended sessions that have a task and no result yet."""
    jobs = []
    for folder in folders:
        info = program.read_json(os.path.join(folder, "session.json"), {})
        stop = next((r for r in program.read_log(folder) if r["kind"] == "stop"), None)
        out = os.path.join(folder, "result.json")
        if stop is None or not info.get("task") or os.path.exists(out):
            continue
        kept = stop.get("designs") or []
        path = kept[0]["file"] if kept else ""
        if path and not os.path.exists(path):  # (the round was moved)
            path = os.path.join(folder, "finished", os.path.basename(path))
        jobs.append(
            {"task": info["task"], "file": path, "answer": stop.get("answer", ""), "out": out}
        )
    if not jobs:
        return
    with tempfile.TemporaryDirectory(prefix="ai-try-") as folder:
        listed = os.path.join(folder, "jobs.json")
        program.write_json(listed, jobs)
        code, said = freecad("from ai_tasks import checks; checks.main(%r)" % listed)
    if any(not os.path.exists(job["out"]) for job in jobs):
        raise program.Problem("the checks stopped (%d): %s" % (code, said[-1500:]))


def row_of(folder):
    """What the table says of one session."""
    info = program.read_json(os.path.join(folder, "session.json"), {})
    rows = program.read_log(folder)
    result = program.read_json(os.path.join(folder, "result.json"))
    calls = [r for r in rows if r["kind"] == "call"]
    start = next((r for r in rows if r["kind"] == "start"), {})
    stop = next((r for r in rows if r["kind"] == "stop"), None)
    begun = next(
        (r["at"] for r in rows if r["kind"] in ("show", "find", "call")), start.get("at", 0)
    )
    pixels = sum(w * h for r in calls for w, h in r.get("pictures", []))
    failed = [c for c in (result or {}).get("checks", []) if not c[1]]
    status = stop["status"] if stop else info.get("state", "?")
    solved = None if result is None else not failed
    return {
        "folder": folder,
        "task": info.get("task") or "-",
        "version": info.get("version", "?"),
        "tools": info.get("tools", "?"),
        "solved": solved,
        "passed": (
            ""
            if result is None
            else "%d/%d" % (len(result["checks"]) - len(failed), len(result["checks"]))
        ),
        "says": status,
        "wrong_but_fine": solved is False and status == "done",
        "calls": len(calls),
        "refused": sum(r["refused"] for r in calls),
        "searches": sum(r["kind"] in ("find", "unloaded") for r in rows),
        "read": sum(
            r.get("characters", 0)
            for r in rows
            if r["kind"] in ("start", "find", "unloaded", "call")
        ),
        "start": start.get("characters", 0),
        "written": sum(r.get("written", 0) for r in calls),
        "pictures": round(pixels / PICTURE),
        "seconds": sum(r["seconds"] for r in calls),
        "whole": (stop["at"] - begun) if stop else 0.0,
        "failed": failed,
        "loose": (result or {}).get("loose", []),
    }


COLUMNS = (
    ("task", "task", "%s"),
    ("version", "version", "%s"),
    ("tools", "tools", "%s"),
    ("solved", "solved", "%s"),
    ("passed", "checks", "%s"),
    ("says", "says", "%s"),
    ("wrong_but_fine", "wrong, said fine", "%s"),
    ("calls", "calls", "%d"),
    ("refused", "refused", "%d"),
    ("searches", "searches", "%d"),
    ("read", "characters read", "%d"),
    ("start", "of it at the start", "%d"),
    ("written", "written", "%d"),
    ("pictures", "picture tokens", "%d"),
    ("seconds", "s in Fission 180", "%.1f"),
    ("whole", "s in all", "%.0f"),
)


def table(rows, columns=COLUMNS):
    """The rows as a Markdown table."""

    def cell(key, form, value):
        if value is None:
            return "?"
        if isinstance(value, bool):
            return ("yes" if value else "no") if key == "solved" else ("YES" if value else "")
        return form % value

    lines = [[title for _key, title, _form in columns]]
    lines += [[cell(key, form, row[key]) for key, _title, form in columns] for row in rows]
    widths = [max(len(line[i]) for line in lines) for i in range(len(columns))]
    text = ["| " + " | ".join(c.ljust(w) for c, w in zip(line, widths)) + " |" for line in lines]
    text.insert(1, "|" + "|".join("-" * (w + 2) for w in widths) + "|")
    return "\n".join(text)


def sums(rows):
    """One row for each version and tool list: how many were solved, the rest on average
    (of the checked sessions: one that never began would make a version look quick)."""
    groups = {}
    for row in rows:
        groups.setdefault((row["version"], row["tools"]), []).append(row)
    out = []
    for (version, tools), found in sorted(groups.items()):
        known = [r for r in found if r["solved"] is not None]
        line = {"version": version, "tools": tools, "sessions": len(found)}
        line["solved"] = "%d of %d" % (sum(r["solved"] for r in known), len(known))
        line["wrong_but_fine"] = str(sum(r["wrong_but_fine"] for r in known))
        for key in (
            "calls",
            "refused",
            "searches",
            "read",
            "written",
            "pictures",
            "seconds",
            "whole",
        ):
            line[key] = sum(r[key] for r in known or found) / float(len(known or found))
        out.append(line)
    return out


SUMS = (
    ("version", "version", "%s"),
    ("tools", "tools", "%s"),
    ("solved", "solved", "%s"),
    ("wrong_but_fine", "wrong, said fine", "%s"),
    ("calls", "calls", "%.1f"),
    ("refused", "refused", "%.1f"),
    ("searches", "searches", "%.1f"),
    ("read", "characters read", "%.0f"),
    ("written", "written", "%.0f"),
    ("pictures", "picture tokens", "%.0f"),
    ("seconds", "s in Fission 180", "%.1f"),
    ("whole", "s in all", "%.0f"),
)


def main(folders, details=False):
    if not folders:
        raise program.Problem("no session there")
    check(folders)
    rows = sorted((row_of(f) for f in folders), key=lambda r: (r["task"], r["version"], r["tools"]))
    print(table(rows))
    print("\nOn average for each version and tool list:\n")
    print(table(sums(rows), SUMS))
    for row in rows:
        if details and (row["failed"] or row["loose"]):
            print("\n%s" % row["folder"])
            for what, _fine, found in row["failed"]:
                print("  not right: %s (found: %s)" % (what, found))
            if row["loose"]:
                print("  can still be dragged: %s" % ", ".join(row["loose"]))
    return 0


def play(folder, script):
    """Plays a scripted model: its calls and its last words."""
    kind = program.read_json(os.path.join(folder, "session.json"))["tools"]
    if kind == "search":
        names = sorted({name for name, _args in script["calls"]})
        program.ask(folder, "find", "select:" + ",".join(names))
    work = os.path.join(os.path.abspath(folder), "work")
    for name, args in script["calls"]:
        written = json.dumps(args).replace("THEIR_FOLDER", work)  # (a file the person has)
        text = program.ask(folder, "call", name, json.loads(written))
        if text.startswith("Error: "):
            print("[Fission 180]   %s refused: %s" % (name, text[:600]))
    program.ask(folder, "stop", "done", script["answer"])


def prove(names, round_folder=None, code=None):
    """Every check of a task passes for its scripted solution; a wrong one fails the checks it
    was made to fail and no other, and Fission 180 refuses none of their calls."""
    from ai_tasks import scripted, tasks

    unknown = [n for n in names if n not in tasks.BY_ID]
    if unknown:
        raise program.Problem("no task %s" % ", ".join(unknown))
    names = names or [t["id"] for t in tasks.TASKS]
    top = round_folder or tempfile.mkdtemp(prefix="ai-try-prove-")
    plan = []
    for name in names:
        scripts = [("solution", scripted.SOLUTIONS[name])]
        if name in scripted.OTHER_WAYS:
            scripts.append(("another-way", scripted.OTHER_WAYS[name]))
        scripts += [("wrong-%d" % (i + 1), w) for i, w in enumerate(scripted.WRONG[name])]
        for kind, script in scripts:
            folder = program.begin(top, name, code, "search", "%s-%s" % (name, kind))
            play(folder, script)
            plan.append((name, kind, script, folder))
    check([p[3] for p in plan])
    bad = 0
    for name, kind, script, folder in plan:
        row = row_of(folder)
        failed = [c[0] for c in row["failed"]]
        fine = sorted(failed) == sorted(script.get("caught", [])) and not row["refused"]
        bad += not fine
        print(
            "[Fission 180] ai_try %s %s %s: %s%s"
            % (
                "PASS" if fine else "FAIL",
                name,
                kind,
                row["passed"],
                "" if not failed else ", not right: " + "; ".join(failed),
            )
        )
        if not fine or (kind == "solution" and row["loose"]):
            for what, _fine, found in row["failed"]:
                print("[Fission 180]     %s: found %s" % (what, found))
            if row["loose"]:
                print("[Fission 180]     can still be dragged: %s" % ", ".join(row["loose"]))
    print("[Fission 180] ai_try prove: %d runs, %d wrong (%s)" % (len(plan), bad, top))
    if not bad and not round_folder:
        shutil.rmtree(top, ignore_errors=True)
    return 1 if bad else 0
