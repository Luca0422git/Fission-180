#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""A run of random parts (README.md): makes the recipes up, has them played in FreeCAD in separate processes, and
writes down what came of each. One part that crashes, hangs or comes out wrong never stops the run.

    night.py --out DIR [--seed N] [--parts N] [--minutes N] [--workers N] [--hands N] [--recipes FILE] [--aside]

--workers go through the tools (many parts), --hands click and type in a window of their own (few, one a minute). A
file DIR/stop ends the run at once, with its report; --aside makes one when a build waits for this machine."""

import argparse
import collections
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import known  # noqa: E402
import make  # noqa: E402
import nights  # noqa: E402

BATCH = 12  # parts per process: a fresh one now and then keeps memory small
BY_HAND = 6  # ... and in one window
QUIET = 180  # seconds without a line from a part: it hangs
HANDS = 1_000_000  # the numbers of the parts made by hand start here
SHRINK = 90  # seconds to cut one failure down
ASIDE = 120  # seconds between two looks for a build that waits


class Run:
    def __init__(self, args):
        self.args, self.lock = args, threading.Lock()
        self.out = Path(args.out).resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        self.end = time.time() + 60 * args.minutes
        self.next, self.results, self.recipes = args.first, [], {}
        self.by_hand = HANDS + args.first
        self.given = None
        if args.recipes:
            self.given = [json.loads(line) for line in open(args.recipes, encoding="utf-8")]

    def over(self):
        """The time is up, or somebody wants it to stop."""
        return time.time() > self.end or (self.out / "stop").exists()

    def step_aside(self):
        """Looks now and then whether a build waits for this machine."""
        while not self.over():
            time.sleep(ASIDE)
            waiting = nights.waiting()
            if waiting:
                (self.out / "stop").write_text("a build waits for this machine: %s" % waiting, encoding="utf-8")

    # -- the parts -----------------------------------------------------------------------------------
    def batch(self, by_hand):
        """The next few recipes, [] when the run is over."""
        more = BY_HAND if by_hand else BATCH
        with self.lock:
            if self.over():
                return []
            if self.given is not None:
                batch, self.given = self.given[:more], self.given[more:]
                return batch
            if by_hand:
                first, last = self.by_hand, self.by_hand + more
                self.by_hand = last
            else:
                first = self.next
                last = min(first + more, self.args.first + self.args.parts)
                self.next = last
        made = subprocess.run(
            [sys.executable, str(HERE / "make.py"), "--json", str(self.args.seed), str(first), str(last - first)],
            capture_output=True, text=True, check=False)
        if made.returncode:
            self.note({"recipe": "%s/%s" % (self.args.seed, first), "stage": "making it up", "faults": [["error", made.stderr[-1500:]]]})
        return [json.loads(line) for line in made.stdout.splitlines()]

    def note(self, line, recipe=None):
        with self.lock:
            self.results.append(line)
            with open(self.out / "results.jsonl", "a", encoding="utf-8") as out:
                out.write(json.dumps(line) + "\n")
            if line.get("faults") and recipe:
                with open(self.out / "failed.jsonl", "a", encoding="utf-8") as out:
                    out.write(json.dumps(recipe) + "\n")

    def work(self, number):
        by_hand = number >= self.args.workers
        try:
            while True:
                left = self.batch(by_hand)
                if not left:
                    return
                while left:
                    left = self.play(number, left, by_hand)
        except Exception as why:  # one worker's trouble is not the night's
            self.note({"recipe": "worker %d" % number, "stage": "the run itself", "faults": [["error", repr(why)]]})

    def play(self, number, recipes, by_hand=False):
        """Plays them in one process -> the ones that are left after a crash or a hang."""
        by_key = {"%s/%s" % (r["seed"], r["number"]): r for r in recipes}
        todo, lines, log = (self.out / ("%s-%d" % (n, number)) for n in ("todo", "lines", "log"))
        todo.write_text("".join(json.dumps(r) + "\n" for r in recipes), encoding="utf-8")
        lines.write_text("", encoding="utf-8")
        env = dict(os.environ, NIGHT_RECIPES=str(todo), NIGHT_OUT=str(lines))
        doing, done, over, closed, read = None, set(), False, False, 0

        def news():
            """What it wrote since the last look, noted at once -> was there any?"""
            nonlocal doing, over, closed, read
            with open(lines, encoding="utf-8") as told:
                told.seek(read)
                fresh = told.read()
            fresh = fresh[: fresh.rfind("\n") + 1]
            read += len(fresh.encode("utf-8"))
            for line in map(json.loads, fresh.splitlines()):
                if line["stage"] == "done":
                    over = True
                elif line["stage"] == "closed":
                    closed = True
                elif line["stage"] == "doing":
                    doing = line
                else:
                    done.add(line["recipe"])
                    self.note(line, line.pop("drawn", None) or by_key.get(line["recipe"]))
            return bool(fresh)

        hangs = False
        with open(log, "w", encoding="utf-8") as told:
            command = [str(HERE / "win.sh"), str(self.out / "hands"), "7200"] if by_hand else [str(HERE / "fc.sh"), str(HERE / "one.py"), "7200"]
            process = subprocess.Popen(command, env=env, stdout=told, stderr=told, start_new_session=True)
            since = time.time()
            while process.poll() is None:
                time.sleep(0.5)
                if news():
                    since = time.time()
                if self.over() or time.time() - since > QUIET:
                    hangs = time.time() - since > QUIET
                    os.killpg(process.pid, signal.SIGKILL)  # (the group made for it above)
                    process.wait()
        news()
        if over or (self.over() and not hangs):  # (the night is over: the part in work is nobody's failure)
            return []
        if closed:  # (a window that met something wrong: the rest gets a fresh one)
            return [r for k, r in by_key.items() if k not in done]
        tail = [t for t in log.read_text(encoding="utf-8", errors="replace").splitlines() if t.strip() and "%)" not in t]
        tail = " | ".join(tail[-6:])[-1500:]
        if doing is None or doing["recipe"] in done:
            self.note({"recipe": "worker %d" % number, "stage": "starting FreeCAD", "faults": [["error", tail]]})
            return [] if doing is None else [r for k, r in by_key.items() if k not in done]
        words = "after %d s without a word" % QUIET if hangs else "exit %s: %s" % (process.returncode, tail)
        self.note({"recipe": doing["recipe"], "stage": doing["what"], "faults": [["hangs" if hangs else "crash", words]]},
                  by_key[doing["recipe"]])
        return [r for k, r in by_key.items() if k not in done and k != doing["recipe"]]

    # -- the first of each kind, cut down to the steps that matter -------------------------------------
    def groups(self):
        """{what failures have in common: [lines]}, wrong shapes and crashes first, then what Fission said no to."""
        groups = collections.defaultdict(list)
        for line in self.results:
            if line.get("faults"):
                groups[key_of(line)].append(line)
        return dict(sorted(groups.items(), key=lambda i: (i[0].startswith("refused"), -len(i[1]))))

    def shrink_all(self):
        failed = {}
        if (self.out / "failed.jsonl").exists():
            for text in open(self.out / "failed.jsonl", encoding="utf-8"):
                recipe = json.loads(text)
                failed["%s/%s" % (recipe["seed"], recipe["number"])] = recipe
        todo = []
        for turn in range(self.args.shrink):  # (one of each kind, then a second one of each: some kinds are two)
            for key, lines in self.groups().items():
                lines = sorted((r for r in lines if r["recipe"] in failed), key=lambda r: len(failed[r["recipe"]]["steps"]))
                if len(lines) > turn and lines[0]["faults"][0][0] not in ("crash", "hangs"):
                    todo.append(failed[lines[turn]["recipe"]])

        def work(number):
            while True:
                with self.lock:
                    if not todo or (self.out / "stop").exists():
                        return
                    recipe = todo.pop(0)
                self.shrink(number, recipe)

        self.together(work, self.args.workers + self.args.hands)

    def shrink(self, number, recipe):
        small = self.out / ("small-%s-%s.json" % (recipe["seed"], recipe["number"]))
        given = self.out / ("todo-small-%d" % number)
        given.write_text(json.dumps(recipe) + "\n", encoding="utf-8")
        lines = self.out / ("lines-small-%d" % number)
        lines.write_text("", encoding="utf-8")
        env = dict(os.environ, NIGHT_RECIPES=str(given), NIGHT_OUT=str(lines), NIGHT_SHRINK=str(SHRINK))
        with open(self.out / ("log-small-%d" % number), "w", encoding="utf-8") as told:
            process = subprocess.Popen([str(HERE / "fc.sh"), str(HERE / "one.py"), str(SHRINK + 60)], env=env, stdout=told,
                                       stderr=told, start_new_session=True)
            while process.poll() is None:
                time.sleep(0.5)
                if (self.out / "stop").exists():
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
        for text in lines.read_text(encoding="utf-8").splitlines():
            found = json.loads(text)
            if found.get("small"):
                small.write_text(json.dumps(found["small"]), encoding="utf-8")
            elif "small" in found and recipe["number"] >= HANDS:
                small.with_suffix(".same").write_text("the tools make this one right", encoding="utf-8")

    @staticmethod
    def together(work, count):
        workers = [threading.Thread(target=work, args=(n,)) for n in range(count)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()

    # -- what came of it -----------------------------------------------------------------------------
    def report(self, minutes):
        good = sum(1 for r in self.results if r["stage"] == "end")
        skipped = sum(1 for r in self.results if r["stage"] == "skipped")
        groups = self.groups()
        no = sum(len(lines) for key, lines in groups.items() if key.startswith("refused"))
        bad = sum(len(lines) for lines in groups.values()) - no
        out = ["%d parts in %.0f minutes: %d the same both ways, %d different or broken, %d where Fission 180 said no, %d skipped" % (
            good + bad + no + skipped, minutes, good, bad, no, skipped)]
        clicked = [r for r in self.results if by_hand(r["recipe"])]
        out.append("(%d of them clicked and typed in the window)" % len(clicked))
        if (self.out / "stop").exists():
            out.append("Ended early: %s" % ((self.out / "stop").read_text(encoding="utf-8").strip() or "it was asked to stop"))
        for key, lines in groups.items():
            out.append("\n%d x %s   (%s)" % (len(lines), key, ", ".join(str(r["recipe"]) for r in lines)[:120]))
            shown = 0
            for line in lines:
                small = self.out / ("small-%s.json" % line["recipe"].replace("/", "-"))
                if small.exists():
                    found = json.loads(small.read_text(encoding="utf-8"))
                    out.append("  %s, the steps that matter:" % line["recipe"])
                    out += ["      " + text for text in make.words(found["recipe"])]
                    out += ["      => %s: %s" % (what, words[-300:]) for what, words in found["faults"][:3]]
                    shown += 1
                elif small.with_suffix(".same").exists():
                    out.append("  %s: only by hand, the tools make this one right" % line["recipe"])
            if not shown:
                first = min(lines, key=lambda r: r.get("seconds", 1e9))
                out.append("  %s, %s: %s" % (first["recipe"], first["stage"], " ".join(first["faults"][0][1].split())[-600:]))
        (self.out / "report.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
        return out


def key_of(line):
    """What failures of one cause have in common: the kind, the tool or change, the words without their numbers."""
    kind, words = line["faults"][0]
    stage = re.sub(r"\d+", "", " ".join(line["stage"].split()[2:3]))
    if stage.startswith("{"):
        stage = "after " + stage.strip('{":')
        name = re.search(r'": "([a-z]+)', line["stage"])
        stage += " " + name.group(1) if name else ""
    if kind in ("refused", "error", "red"):
        words = re.sub(r"-?\d+(\.\d+)?", "#", words.strip().splitlines()[-1])[:110]
        words = re.sub(r"\(AI:[^)]*\)|'[^']*'", "", words)
    else:
        words = ""
    return ("%s at %s %s%s" % (kind, stage, words, " (by hand)" * by_hand(line["recipe"]))).strip()


def by_hand(key):
    number = str(key).split("/")[-1]
    return number.isdigit() and int(number) >= HANDS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--parts", type=int, default=10**9)
    parser.add_argument("--minutes", type=float, default=480)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--hands", type=int, default=1)
    parser.add_argument("--recipes")
    parser.add_argument("--shrink", type=int, default=1, help="so many of each kind of failure are cut down")
    parser.add_argument("--aside", action="store_true", help="stop when a build waits for this machine (nights.py)")
    parser.add_argument("--again", action="store_true", help="only cut down and report what is in --out")
    off = known.wrong()
    if off:  # (a test that calculates wrong finds bugs that are none)
        sys.exit("the maths is wrong for: %s (known.py); nothing was tried" % ", ".join(off))
    run = Run(parser.parse_args())
    began = time.time()
    if run.args.again:
        run.results = [json.loads(line) for line in open(run.out / "results.jsonl", encoding="utf-8")]
    else:
        if run.args.aside:
            threading.Thread(target=run.step_aside, daemon=True).start()
        run.together(run.work, run.args.workers + run.args.hands)
    minutes = (time.time() - began) / 60
    run.report(minutes)  # (there already, should the rest be cut off)
    run.shrink_all()
    print("\n".join(run.report(minutes)))


if __name__ == "__main__":
    main()
