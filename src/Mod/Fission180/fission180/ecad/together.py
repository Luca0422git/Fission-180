# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several files written as one: all of them, or none and the folder is as it was."""

import os
import tempfile
from ..i18n import tr


def write(goals):
    """`goals`: {path: bytes}. All are written beside their places first and only then put there; when one cannot be (a full
    disk, a file that another program holds) those that were there come back. Raises OSError."""
    ready, aside = [], []
    try:
        for goal, data in goals.items():
            goal = str(goal)
            if os.path.isdir(goal):
                raise IsADirectoryError(21, tr("A folder has that name"), goal)
            handle, made = tempfile.mkstemp(prefix=".fission180-", dir=os.path.dirname(goal) or ".")
            ready.append((made, goal))
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            os.chmod(made, 0o644)
        try:
            for made, goal in ready:
                old = made + ".old"
                if os.path.lexists(goal):
                    os.replace(goal, old)
                else:
                    old = ""
                aside.append((goal, old))
                os.replace(made, goal)
        except OSError:
            done, aside = aside, []
            for goal, old in done:
                try:
                    if old:
                        os.replace(old, goal)
                    elif os.path.lexists(goal):
                        os.unlink(goal)
                except OSError:
                    pass  # (it stays beside its place)
            raise
    finally:
        for place in [made for made, _goal in ready] + [old for _goal, old in aside if old]:
            try:
                os.unlink(place)
            except OSError:
                pass
