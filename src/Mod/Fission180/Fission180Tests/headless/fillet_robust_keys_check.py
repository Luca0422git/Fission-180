# SPDX-License-Identifier: LGPL-2.1-or-later
"""What fillet_robust remembers about a part (the groups that failed at some sizes, the
groups that were in the way a moment ago, the corners the one run builds) is that part's,
never another's: those were keyed by shape.hashCode() alone, a number from the part's address
in memory, so a part made after another was freed could take its number and be refused at
sizes only the old part failed at. Now they are keyed by fillet_robust._shape_token (each part,
told by isSame, gets a number no other part ever gets). Run in real FreeCAD without a window
(Fission180Tests/unit/test_fillet_robust_keys_freecad.py runs it).

Every hash is made to collide here (fillet_robust._hash returns one number), and the group
builder is a stub that counts its calls: a group that failed on part A is skipped on A (as
before), never on part B.

Prints "[Fission 180] fillet keys OK|BAD <what>" per check, and "... done <n>".
"""

import FreeCAD as App
import Part

from fission180 import fillet_robust

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("[Fission 180] fillet keys %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def case_tokens():
    a = Part.makeBox(10, 10, 10)
    b = Part.makeBox(30, 20, 10)
    first = fillet_robust._shape_token(a)
    _print(first is not None, "a part gets a number (%r)" % first)
    _print(fillet_robust._shape_token(a) == first, "the same part gets the same number")
    _print(
        fillet_robust._shape_token(Part.Shape(a)) == first,
        "another handle on the same part (isSame) gets the same number",
    )
    _print(fillet_robust._shape_token(b) != first, "another part gets another number")
    seen = {first, fillet_robust._shape_token(b)}
    fresh = True
    for i in range(fillet_robust._KEEP_TOKENS + 4):
        token = fillet_robust._shape_token(Part.makeBox(1 + i, 2, 3))
        fresh = fresh and token not in seen
        seen.add(token)
    _print(fresh, "numbers are never given twice (%d parts)" % len(seen))
    _print(
        fillet_robust._shape_token(a) not in seen,
        "a part that dropped out of the list gets a new number (what was remembered about it"
        " is not taken for another part that got the old one)",
    )


def case_collisions():
    """All hashes equal: what failed on A must not be taken for B."""
    real_hash, real_group = fillet_robust._hash, fillet_robust._group
    calls = []

    def stub_group(kind, shape, work, part, tag, once, alone):
        calls.append(shape)
        return None  # (the group fails)

    fillet_robust._hash = lambda shape: 42
    fillet_robust._group = stub_group
    try:
        fillet_robust.reset()
        fillet_robust._STATE["fails"].clear()
        del fillet_robust._STATE["suspects"][:]
        a = Part.makeBox(10, 10, 10)
        b = Part.makeBox(40, 30, 20)
        items = [(1, 5.0, 5.0)]
        _print(
            fillet_robust._shape_token(a) != fillet_robust._shape_token(b),
            "two parts with one hash get two numbers",
        )
        fillet_robust._by_groups("fillet", a, items, None, None, ran=True)
        _print(len(calls) == 1, "A's group is built once and fails (%d)" % len(calls))
        fillet_robust._by_groups("fillet", a, items, None, None, ran=True)
        _print(len(calls) == 1, "asked again on A, it is not built again (%d)" % len(calls))
        fillet_robust._by_groups("fillet", b, items, None, None, ran=True)
        _print(
            len(calls) == 2 and calls[-1] is b,
            "on B (same hash, same edge and size) it is built: A's failure is A's (%d)"
            % len(calls),
        )
        suspects = list(fillet_robust._STATE["suspects"])
        _print(
            len({key[0] for key in suspects}) == 2,
            "A and B are two suspects, not one (%r)" % [key[0] for key in suspects],
        )
    finally:
        fillet_robust._hash = real_hash
        fillet_robust._group = real_group
        fillet_robust._STATE["fails"].clear()
        del fillet_robust._STATE["suspects"][:]
        del fillet_robust._STATE["tokens"][:]


def main():
    for case in (case_tokens, case_collisions):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
    print("[Fission 180] fillet keys done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
