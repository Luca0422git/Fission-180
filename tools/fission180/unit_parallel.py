#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The unit tests, several files at a time (tools/fission180/run_tests.sh --only unit).

    python3 tools/fission180/unit_parallel.py [--jobs N] [--log FILE] [--share K/N] [PATTERN...]
    python3 tools/fission180/unit_parallel.py --learn LOG...    # write the seconds anew, from the logs of
                                                                # the unit jobs of one of GitHub's runs

Every test file runs in a Python of its own, as many at once as the machine has processors: one
after the other they took 40 of the release's 60 minutes (2026-12-22, 0.1.0-beta.4.5.3 was cut off).
A file whose checks measure time, or that needs something only one program can have, says
ALONE = True: those run at the end, one by one. A file of plain test functions (pytest's way: those of the
Electronics workspace) runs with pytest, every other one with unittest. PATTERN: only files with it in their name.
--share K/N: the K-th of N shares, for machines side by side (GitHub's tests since 2026-12-23: all of
them took 79 of a job's 90 minutes, and the golden models after them were cut off). They take about as
long as each other: every run says how long its files took, and unit_seconds.json beside this file keeps
that (one half took 65 minutes and the other 45, 2026-12-30). A file it does not know counts as USUAL_S.

The last lines say what failed, as unittest does. A file that runs no test at all counts as failed
(before Python 3.12 unittest calls that OK). The exit code is 0 only when every file passed.
"""

import argparse
import concurrent.futures
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MODULE = os.path.join(ROOT, "src", "Mod", "Fission180")
UNIT = os.path.join(MODULE, "Fission180Tests", "unit")
ONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unit_one.py")
LIMIT = 7200  # seconds one file may take (for one that hangs: cooling took 41 minutes on Luca's server, 2026-12-30)
_ALONE = re.compile(r"^ALONE = True\b", re.M)
_PYTEST = re.compile(r"^(?:import pytest|from pytest import|(?:async )?def test_)", re.M)  # (unittest passes such functions over)
_RAN = re.compile(r"^Ran (\d+) tests? in", re.M)
SECONDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unit_seconds.json")
USUAL_S = {True: 40.0, False: 1.0}  # a file whose time is not known: with FreeCAD in it, without
_TOOK = re.compile(r"seconds of each: (.*)$", re.M)
_SKIPPED = re.compile(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", re.M)


def alone(path):
    with open(path, "r", encoding="utf-8") as handle:
        return bool(_ALONE.search(handle.read()))


def with_pytest(path):
    with open(path, "r", encoding="utf-8") as handle:
        return bool(_PYTEST.search(handle.read()))


def counts(text, pytest):
    """(tests, skipped) of a run's output. (pytest's last line: "== 3 failed, 40 passed, 1 skipped in 2.10s ==")"""
    if not pytest:
        ran, skipped = _RAN.search(text), _SKIPPED.search(text)
        return int(ran.group(1)) if ran else 0, int(skipped.group(1)) if skipped else 0
    last = next((line for line in reversed(text.splitlines()) if re.match(r"=+ .* in [\d.]+s", line)), "")
    found = {word: int(n) for n, word in re.findall(r"(\d+) (failed|passed|skipped|xfailed|xpassed|error)", last)}
    return sum(found.values()) - found.get("error", 0), found.get("skipped", 0)


def seconds(path=SECONDS):
    """{file name without test_ and .py: seconds} as they were learned, {} without."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return {str(k): float(v) for k, v in json.load(handle).items()}
    except (OSError, ValueError):
        return {}


def short(path):
    return os.path.basename(path)[5:-3]


def about(path, known):
    """How long the file takes, as far as one knows."""
    return known.get(short(path), USUAL_S["freecad" in os.path.basename(path)])


def order(paths, known=None):
    """The slow ones first, so that none is left over at the end."""
    known = seconds() if known is None else known
    return sorted(paths, key=lambda p: (-about(p, known), -os.path.getsize(p), p))


def share(paths, which, known=None, jobs=4):
    """The K-th of N shares ("K/N") of the files, about as long as the others; all shares together: every file.
    (`jobs` at a time, but one that runs alone.)"""
    index, count = (int(n) for n in which.split("/"))
    if not 1 <= index <= count:
        raise ValueError("--share must be K/N with 1 <= K <= N, e.g. 1/2")
    known = seconds() if known is None else known
    out = [[0.0, []] for _ in range(count)]
    apart = [p for p in paths if alone(p)]
    for path in order(apart, known) + order((p for p in paths if p not in apart), known):
        least = min(out, key=lambda s: s[0])  # (the first of equals: the same on every machine)
        least[0] += about(path, known) / (1 if path in apart else jobs)
        least[1].append(path)
    return sorted(out[index - 1][1])


def learn(logs, path=SECONDS):
    """Write unit_seconds.json from what runs said (the files that took a second or more)."""
    found = {}
    for log in logs:
        with open(log, "r", encoding="utf-8", errors="replace") as handle:
            for said in _TOOK.findall(handle.read()):
                found.update((name, int(took)) for name, took in re.findall(r"(\w+) (\d+)", said))
    if found:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(found, handle, indent=0, sort_keys=True)
            handle.write("\n")
    return found


def surroundings(jobs):
    """The programs' environment. Several at a time: the simulation's solver gets one processor each. (Left to
    itself every one takes all but one, and four of them at once mostly waited for one another.)"""
    env = dict(os.environ)
    if jobs > 1:
        env.setdefault("OMP_NUM_THREADS", "1")
    return env


def memory_left(path="/proc/meminfo"):
    """How many MB of the machine's memory are free, None where that is not told."""
    try:
        with open(path, "r", encoding="ascii") as handle:
            return int(re.search(r"^MemAvailable:\s+(\d+) kB", handle.read(), re.M).group(1)) // 1024
    except (OSError, AttributeError):
        return None


class Diary:
    """Says every few minutes which files run and how much memory is left: when GitHub's machine is taken away in the
    middle, the log on the page is all there is (7.1.1's trial, 2026-12-30: 47 minutes, and not a word in it)."""

    def __init__(self, every=180.0, say=print):
        self.every, self.say, self.began = every, say, time.monotonic()
        self.now, self.done, self._over = {}, 0, threading.Event()

    def __enter__(self):
        threading.Thread(target=self._keep, daemon=True).start()
        return self

    def __exit__(self, *_exc):
        self._over.set()

    def _keep(self):
        while not self._over.wait(self.every):
            self.say(self.line(), flush=True)

    def line(self):
        now, free = time.monotonic(), memory_left()
        running = ", ".join("%s %d s" % (name, now - since) for name, since in sorted(dict(self.now).items()))
        return "%3d min: %d files done, %s MB of memory left; running: %s" % (
            (now - self.began) / 60, self.done, "?" if free is None else free, running or "nothing")

    def run(self, path, env=None):
        self.now[short(path)] = time.monotonic()
        try:
            return run(path, env)
        finally:
            self.now.pop(short(path), None)
            self.done += 1


def run(path, env=None):
    """(file, passed, output, tests, skipped, seconds)"""
    began = time.monotonic()
    one = [sys.executable, ONE]  # (-m, with longer limits for the programs a test starts)
    command = one + ["unittest", "discover", "-v", "-s", "Fission180Tests/unit"]
    command += ["-p", os.path.basename(path)]
    pytest = with_pytest(path)
    if pytest:
        command = one + ["pytest", "-v", "-s", "-p", "no:cacheprovider", "--color=no", path]  # (-s: a crash keeps its last words)
    try:
        done = subprocess.run(
            command, cwd=MODULE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=LIMIT,
            stdin=subprocess.DEVNULL, env=env,
        )
        text, code = done.stdout.decode("utf-8", "replace"), done.returncode
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or b"").decode("utf-8", "replace")
        text += "\n" + "=" * 70 + "\nFAIL: %s took more than %d s\n" % (os.path.basename(path), LIMIT)
        code = 1
    if pytest and "No module named pytest" in text:
        text += "\n[Fission 180] this file needs pytest: tools/fission180/gui_env.sh --install, or pip install pytest\n"
    tests, left = counts(text, pytest)
    if not tests and code == 0 or code == 5:
        text += "\n" + "=" * 70 + "\nFAIL: %s ran no test\n" % os.path.basename(path)
        code = 1
    return os.path.basename(path), code == 0, text, tests, left, time.monotonic() - began


def failures(text):
    """What unittest or pytest says about the tests that failed, without the list of those that ran."""
    said = re.search(r"^=+ (?:FAILURES|ERRORS) =+$", text, re.M)
    if said:
        return text[said.start() :].strip()
    at = text.find("\n" + "=" * 70)
    if at < 0:
        return text[-3000:].strip()  # (it ended before it could say: a crash)
    return re.split(r"\n-{70}\nRan \d+ tests? in", text[at + 1 :])[0].strip()


def main(argv):
    parse = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parse.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parse.add_argument("--log", default="")
    parse.add_argument("--share", default="1/1")
    parse.add_argument("patterns", nargs="*")
    if argv[:1] == ["--learn"] and argv[1:]:
        found = learn(argv[1:])
        print("[Fission 180] %d unit test files timed, %d s" % (len(found), sum(found.values())))
        return 0 if found else 1
    args = parse.parse_args(argv)
    paths = sorted(glob.glob(os.path.join(UNIT, "test_*.py")))
    if args.patterns:
        paths = [p for p in paths if any(w in os.path.basename(p) for w in args.patterns)]
    paths = share(paths, args.share)
    if not paths:
        print("[Fission 180] no unit test file is called that")
        return 2
    began, results = time.monotonic(), []
    log = open(args.log, "w", encoding="utf-8") if args.log else None
    apart = [p for p in paths if alone(p)]

    def keep(result):
        results.append(result)
        if log:
            log.write("%s\n== %s (%.0f s)\n%s\n" % ("=" * 8, result[0], result[5], result[2]))
            log.flush()

    with Diary() as diary:
        with concurrent.futures.ThreadPoolExecutor(max(args.jobs, 1)) as pool:
            env = surroundings(args.jobs)
            waiting = [pool.submit(diary.run, p, env) for p in order(p for p in paths if p not in apart)]
            for one in concurrent.futures.as_completed(waiting):
                keep(one.result())
        for path in apart:
            keep(diary.run(path))
    if log:
        log.close()
    bad = sorted(r for r in results if not r[1])
    for name, _ok, text, _tests, _left, _took in bad:
        print("=" * 70 + "\n== " + name)
        print("\n".join(failures(text).splitlines()[:120]))
    slow = sorted(results, key=lambda r: -r[5])[:5]
    took = sorted((short(r[0]), round(r[5])) for r in results)
    print("seconds of each: " + ", ".join("%s %d" % one for one in took if one[1]))
    print("the longest: " + ", ".join("%s %.0f s" % (r[0][5:-3], r[5]) for r in slow))
    print("-" * 70)
    print("Ran %d tests in %.0f s (%d files, %d at a time)" % (
        sum(r[3] for r in results), time.monotonic() - began, len(results), args.jobs))
    left = sum(r[4] for r in results)
    print(("FAILED: " + ", ".join(r[0] for r in bad) if bad else "OK") + " (skipped=%d)" % left)
    unasked = sum("FreeCAD not given" in r[2] for r in results)
    if unasked:  # ("OK" was read as "every test passed" once, with these left out)
        print(
            "[Fission 180] NOT ALL RAN: %d files need FreeCAD, which this run was not given. "
            "run_tests.sh --only unit runs them too." % unasked
        )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
