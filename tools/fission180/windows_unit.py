# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's unit tests (plain Python, no FreeCAD window) on Windows, run by
windows_golden.sh with the machine's own Python, as on Linux (FreeCAD's python.exe has FreeCAD and
PySide in it, which many of these tests replace by stand-ins):

    python tools/fission180/windows_unit.py OUT

Every test file is a program of its own, four at a time, so one that hangs or ends Python says
which it was. Writes OUT/unit-windows.log; exit 1 when a test fails that is not in KNOWN.
Why: nearly all tests ran on Linux only, and Luca's PC runs Windows (the 2026-12-21 hunt)."""

import concurrent.futures
import glob
import os
import re
import subprocess
import sys
import time

import unit_parallel

TIMEOUT_S = 420  # (only to end what hangs: these machines need twice the time of the Linux ones)
# tests that cannot pass on Windows, with the reason (never for a real bug: fix that)
_UNIX = "Linux paths / programs of the Linux or Android side"
KNOWN = {
    "test_a_missing_key_stops_the_build_and_says_where_it_comes_from": _UNIX,
    "test_a_new_key_only_on_purpose_and_a_wrong_key_stops": _UNIX,
    "test_half_a_key_stops_even_with_the_override": _UNIX,
    "test_sitecustomize_reports_group_2": _UNIX,
    "test_shared_documents_when_access_is_given_and_it_can_be_written": _UNIX,
    "test_a_folder_that_cannot_be_written_is_told_never_raised": _UNIX,
    "test_progress_and_vr_status": _UNIX,
    "test_unsaved_design_goes_to_home": _UNIX,
    "test_linux_folders": _UNIX,
    "test_source_relative_first": _UNIX,
    "test_the_new_appimage_comes_down_beside_the_old_one": _UNIX,
    "test_the_id_is_the_last_commit_of_the_compiled_part_only": "bash is WSL's there",
    "test_poppler_reads_actual_text": "Git's pdftotext is Xpdf, not Poppler",
    "test_dark_and_light_unchanged": "git checks the icons out with Windows line ends",
    "test_letters_and_arrows_grow_with_the_scale": "another default font in Pillow",
}


def run(module, name):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-m", "unittest", "-v", "Fission180Tests/unit/" + name]
    if unit_parallel.with_pytest(os.path.join(module, "Fission180Tests", "unit", name)):
        command = [sys.executable, "-m", "pytest", "-v", "-s", "-p", "no:cacheprovider", "--color=no", command[-1]]
    started = time.time()
    try:
        done = subprocess.run(
            command, cwd=module, env=env, stdin=subprocess.DEVNULL, timeout=TIMEOUT_S,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )  # fmt: skip
        code, text = done.returncode, done.stdout
    except subprocess.TimeoutExpired as exc:
        code, text = "no end after %d s" % TIMEOUT_S, exc.stdout or b""
    return name, code, text.decode("utf-8", "replace"), time.time() - started


def main():
    out = os.path.abspath(sys.argv[1])
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    module = os.path.join(repo, "src", "Mod", "Fission180")
    files = glob.glob(os.path.join(module, "Fission180Tests", "unit", "test_*.py"))
    names = sorted(os.path.basename(p) for p in files)
    failed, tests = [], 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda name: run(module, name), names))
    with open(os.path.join(out, "unit-windows.log"), "w", encoding="utf-8") as log:
        for name, code, text, seconds in results:
            log.write("==== %s: %s (%.1f s)\n%s\n" % (name, code, seconds, text))
            tests += max(unit_parallel.counts(text, pytest)[0] for pytest in (False, True))
            if code != 0:
                bad = set(re.findall(r"^(?:FAIL|ERROR): (\w+)|^(?:FAILED|ERROR) \S+::(\w+)", text, re.M))
                bad = {one or other for one, other in bad}
                failed.append((name, code, text, bool(bad) and bad <= set(KNOWN)))
    stop = False
    for name, code, text, known in failed:
        stop = stop or not known
        print("[Fission 180] unit %s: %s%s" % (name, code, " (known: see KNOWN)" if known else ""))
        if not known:
            print(unit_parallel.failures(text)[:6000])
    for name, _code, text, _seconds in results:
        if name == "test_windows_files.py":  # (what ran for real: network drives may be missing)
            print("\n".join(r for r in text.splitlines() if "[Fission 180]" in r or "skipped" in r))
    slow = sorted(results, key=lambda r: -r[3])[:6]  # (one grew up to the limit unseen)
    print("[Fission 180] the longest: " + ", ".join("%s %.0f s" % (r[0], r[3]) for r in slow))
    print("[Fission 180] Windows unit tests: %d files, %d tests, %d files failed, %d of them known"
          % (len(names), tests, len(failed), sum(1 for f in failed if f[3])))  # fmt: skip
    sys.exit(1 if stop else 0)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
