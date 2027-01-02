# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of the slim lines at the top of Home, without FreeCAD and without Qt (unit
tested: Fission180Tests/unit/test_notices_core.py). home_notices_ui.py draws them.

  * "Fission 180 closed unexpectedly last time. [Report it] [Dismiss]" (crashlog.py knows
    whether the last session ended without a clean exit);
  * the welcome line, the first time Fission 180 starts only: "Welcome to Fission 180 0.1.0-beta. It
    works like Fusion: the ribbon, the timeline, S for search. This is a beta: save often.
    [Cheat sheet] [Open an example] [Report a problem] [x]". No tour, no popup (Luca: "the
    whole point of fission180 is that its supposed to feel like fusion ... dont overdo it").
"""

import os
from .i18n import tr, trn

CRASH_TEXT = tr("Fission 180 closed unexpectedly last time.")
WELCOME_FLAG = "WelcomeShown"  # the preference (Fission 180's parameter group)


def recover_text(count, crash_said):
    """The recovery line of Home. crash_said: the line under it says already that Fission 180
    closed unexpectedly (two lines said the same in other words)."""
    if crash_said:
        return trn("{n} design has unsaved work that can be recovered.", "{n} designs have unsaved work that can be recovered.", count)
    return trn(
        "Fission 180 did not close properly last time: {n} design has unsaved work that can be recovered.",
        "Fission 180 did not close properly last time: {n} designs have unsaved work that can be recovered.",
        count,
    )

CHEAT_SHEET_URL = (
    "https://github.com/Luca0422git/Fission-180/blob/develop/docs/fission180/cheat-sheet.md"
)

# Where the module keeps its copies (src/Mod/Fission180/docs and /examples: the docs/ folder of
# the repository is not part of an installed Fission 180)
CHEAT_SHEET_FILE = os.path.join("docs", "cheat-sheet.md")
EXAMPLE_FILE = os.path.join("examples", "pi5-case", "pi5_case.FCStd")
EXAMPLE_NAME = "Raspberry Pi 5 case (example).FCStd"  # no-tr (a file's name)


def welcome_text(version):
    return (
        tr("Welcome to Fission 180 {version}. It works like Fusion: the ribbon, the timeline, S for "
        "search. This is a beta: save often.", version=version)
    )


def module_file(module_root, relative):
    """The path of a file the module ships, or "" when it is not there."""
    path = os.path.join(module_root, relative)
    return path if os.path.isfile(path) else ""


class Welcome:
    """Whether the welcome line is shown. The first time it is looked at on a computer that
    has never shown it, it is shown (and the flag is set at once, so the next start does not
    show it again, whatever happens in between); the x hides it for good. Within that first
    session it stays up (Home can be closed and opened again) until the x."""

    def __init__(self, get_flag, set_flag):
        self._get, self._set = get_flag, set_flag
        self._showing = None  # None: not asked yet in this session
        self.closed = False

    def visible(self):
        if self.closed:
            return False
        if self._showing is None:
            try:
                self._showing = not self._get()
            except Exception:
                self._showing = False  # when in doubt, no line
            if self._showing:
                try:
                    self._set(True)
                except Exception:
                    pass
        return bool(self._showing)

    def close(self):
        """The x."""
        self.closed = True
        try:
            self._set(True)
        except Exception:
            pass

    def reset(self):
        """A new session (tests: "the next start")."""
        self._showing = None
        self.closed = False


def example_copy_target(user_data):
    """Where the example is copied to before it is opened: the installed copy may sit in a
    folder that cannot be written (Program Files), and a design is saved with Ctrl+S."""
    return os.path.join(user_data, "Fission180", "examples", EXAMPLE_NAME)
