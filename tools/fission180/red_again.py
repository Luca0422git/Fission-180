#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which scenarios of a share were red: written at the end of a run, read when only the red jobs run again.

GitHub's "re-run failed jobs" runs a whole share again, about an hour, for one scenario that failed by chance. The
others were green on the same commit and the same program, so only the red ones run again (run_tests.sh --red-of).

    red_again.py write FILE KEY SHARE [NAME...]    KEY: the commit and the program, SHARE: "3/11"
    red_again.py read FILE KEY SHARE               prints the red names; nothing when the list does not count

The list does not count, and the whole share runs, when there is no file (the job was cut off), when it is from
another commit, program or share, and when it names nothing (the job was red for another reason).
"""

import json
import sys


def write(path, key, share, names):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"key": key, "share": share, "red": sorted(set(names))}, handle, indent=1)
        handle.write("\n")


def read(path, key, share):
    try:
        with open(path, encoding="utf-8") as handle:
            told = json.load(handle)
        if told["key"] != key or told["share"] != share:
            return []
        return [name for name in told["red"] if isinstance(name, str) and name]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def main(args):
    if len(args) >= 4 and args[0] == "write":
        write(args[1], args[2], args[3], args[4:])
    elif len(args) == 4 and args[0] == "read":
        print("\n".join(read(*args[1:])))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
