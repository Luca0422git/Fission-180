#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which GUI scenarios each test job runs: shares that take about the same time.

    python3 tools/fission180/scenario_shares.py 3/11             # the names of the third share
    python3 tools/fission180/scenario_shares.py --plan 11        # how long each share takes
    python3 tools/fission180/scenario_shares.py --learn LOG...   # write the seconds anew, from the
                                                                 # logs of the scenario jobs of one CI run

run_tests.sh --shard K/N asks here. Every N-th scenario made one job of nine take 85 minutes and
another 54 (2026-12-22, the limit is 90). The seconds are in scenario_seconds.json beside this file;
a scenario it does not know counts as the average, so a new one needs nothing here. Learn them again
when the shares drift apart (the jobs' times are on the Actions page of a run).
"""

import datetime
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SECONDS = os.path.join(HERE, "scenario_seconds.json")
SCENARIOS = os.path.normpath(
    os.path.join(HERE, "..", "..", "src", "Mod", "Fission180", "Fission180Tests", "gui", "scenarios")
)
_DONE = re.compile(r"^(\S+?)Z\s+([a-z0-9_]+): (?:PASS|FAIL)")


def names(folder=SCENARIOS):
    files = (os.path.basename(p)[:-3] for p in glob.glob(os.path.join(folder, "*.py")))
    return sorted(n for n in files if n != "__init__")


def seconds(path=SECONDS):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return {str(k): float(v) for k, v in json.load(handle).items()}
    except (OSError, ValueError):
        return {}


def shares(scenarios, known, count):
    """`count` lists of names: the longest first, each to the share with the least to do."""
    usual = sum(known.values()) / len(known) if known else 1.0
    out = [[0.0, []] for _ in range(count)]
    for name in sorted(scenarios, key=lambda n: (-known.get(n, usual), n)):
        share = min(out, key=lambda s: s[0])  # (the first of equals: the same on every machine)
        share[0] += known.get(name, usual)
        share[1].append(name)
    return [(total, sorted(chosen)) for total, chosen in out]


def learn(logs):
    """{scenario: seconds} from job logs: the time between two results."""
    out = {}
    for path in logs:
        before = None
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if "GUI scenarios" in line and "==" in line:
                    before = _when(line.split("Z", 1)[0])
                found = _DONE.match(line)
                if not found:
                    continue
                now = _when(found.group(1))
                if before is not None and found.group(2) not in out:
                    out[found.group(2)] = round((now - before).total_seconds())
                before = now
    return out


def _when(text):
    return datetime.datetime.fromisoformat(text.lstrip("\ufeff")[:26])


def main(argv):
    if argv[:1] == ["--learn"] and argv[1:]:
        there = set(names())
        new = {k: v for k, v in sorted(learn(argv[1:]).items()) if k in there}
        with open(SECONDS, "w", encoding="utf-8") as handle:
            json.dump(new, handle, indent=0, sort_keys=True)
            handle.write("\n")
        print("[Fission 180] %d of %d scenarios timed, %d s" % (len(new), len(there), sum(new.values())))
        return 0
    if argv[:1] == ["--plan"] and argv[1:]:
        for k, (total, chosen) in enumerate(shares(names(), seconds(), int(argv[1])), 1):
            print("%d/%s: %d scenarios, about %.0f minutes" % (k, argv[1], len(chosen), total / 60.0))
        return 0
    found = re.match(r"^(\d+)/(\d+)$", argv[0]) if len(argv) == 1 else None
    if not found or not 1 <= int(found.group(1)) <= int(found.group(2)):
        print(__doc__, file=sys.stderr)
        return 2
    part, count = int(found.group(1)), int(found.group(2))
    print("\n".join(shares(names(), seconds(), count)[part - 1][1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
