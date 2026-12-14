# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much memory the app uses, written down at a few moments (Android: phones, tablets and the
Quest), so a test on a device tells what it cost: one "[Fission 180] Memory" line in the log and one
line in memory.txt in the app's results folder (F180_RESULTS_DIR, which `adb pull` reaches).

Reads /proc/self/status (VmRSS: memory in use now; VmHWM: the most it has used; VmSwap: what
Android pushed out to its compressed swap, "RAM boost" on some phones). Elsewhere (a PC) it does
nothing. Never raises.
"""
import os
import time

FILE = "memory.txt"
FIELDS = ("VmRSS", "VmHWM", "VmSwap")
STATE = {"t0": None, "notes": []}


def read(path="/proc/self/status"):
    """{field: MB} for FIELDS, from a /proc status file; {} if it cannot be read."""
    out = {}
    try:
        with open(path, "r", encoding="utf-8") as status:
            for line in status:
                name, _, rest = line.partition(":")
                if name in FIELDS:
                    parts = rest.split()
                    if parts and parts[0].isdigit():
                        out[name] = int(parts[0]) / 1024.0  # (kB -> MB)
    except Exception:
        return {}
    return out


def text(when, values, seconds=None):
    """One plain line for the log and the file."""
    parts = ["%s %.0f MB" % (label, values[key]) for key, label in
             (("VmRSS", "in use"), ("VmHWM", "most so far"), ("VmSwap", "swapped out")) if key in values]
    stamp = "" if seconds is None else " at %.0f s" % seconds
    return "Memory (%s%s): %s" % (when, stamp, ", ".join(parts) if parts else "not readable")


def note(when):
    """Writes the line down (Android only: F180_RESULTS_DIR set by the app). Returns the line or
    None. Never raises."""
    try:
        folder = os.environ.get("F180_RESULTS_DIR", "")
        if not folder:
            return None
        now = time.monotonic()
        if STATE["t0"] is None:
            STATE["t0"] = now
        line = text(when, read(), now - STATE["t0"])
        STATE["notes"].append(line)
        try:
            from . import log

            log(line)
        except Exception:
            print("[Fission 180] %s" % line)
        with open(os.path.join(folder, FILE), "a", encoding="utf-8") as handle:
            handle.write(time.strftime("%H:%M:%S ") + line + "\n")
        return line
    except Exception:
        return None
