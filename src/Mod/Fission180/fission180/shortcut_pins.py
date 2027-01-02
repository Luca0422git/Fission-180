# SPDX-License-Identifier: LGPL-2.1-or-later
"""Commands pinned to the command search box (S): Fusion's "Pin to Shortcuts".

Fusion (Autodesk blog on keyboard shortcuts; Autodesk forum "Customizable Keyboard Shortcuts"):
a command's three-dot menu in a toolbar panel's drop-down has Pin to Toolbar, Pin to Shortcuts
and Change Keyboard Shortcut; the commands pinned to the shortcuts show in the box S opens,
above its search, and the same menu unpins them. Fission 180: the same entry in a ribbon
row's options (its three dots, or a right-click on it) and in a right-click on a row of the
search box; the pinned commands are listed first in the box, under "Shortcuts", before
anything is typed, greyed with why when they cannot run now (search_ui).

Per workspace (Guess: Fusion's box offers the commands of the workspace shown, and Fission
180's search lists only those, search_core.for_workspace): a command pinned in Design shows
in Design's box, not in Manufacture's.

Stored as JSON in the parameter Mod/Fission180/Search/Shortcuts: {workspace: [command, ...]}
in the order they were pinned. The pure functions below take and return that dict (unit
tested: test_shortcut_pins); load() / save() talk to FreeCAD.
"""

import json
from .i18n import tr

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180/Search"  # no-tr
KEY = "Shortcuts"

PIN = tr("Pin to Shortcuts")
UNPIN = tr("Unpin from Shortcuts")


def pinned(store, workspace):
    """The commands pinned to `workspace`'s box, in the order they were pinned."""
    return list((store or {}).get(workspace or "design", []))


def is_pinned(store, workspace, command):
    return command in pinned(store, workspace)


def option(store, workspace, command):
    """What a command's options offer for the box: (text, on). Unpin from Shortcuts (on
    False) when it is pinned in this workspace, else Pin to Shortcuts (on True)."""
    if is_pinned(store, workspace, command):
        return UNPIN, False
    return PIN, True


def _copy(store):
    return {k: list(v) for k, v in (store or {}).items()}


def pin(store, workspace, command):
    """New store with `command` pinned at the end of `workspace`'s shortcuts (once)."""
    result = _copy(store)
    row = result.setdefault(workspace or "design", [])
    if command and command not in row:
        row.append(command)
    return result


def unpin(store, workspace, command):
    """New store without `command` in `workspace`'s shortcuts (other workspaces keep it)."""
    result = _copy(store)
    key = workspace or "design"
    row = [x for x in result.get(key, []) if x != command]
    if row:
        result[key] = row
    else:
        result.pop(key, None)
    return result


def entries(store, workspace, listed):
    """The rows the box shows under Shortcuts: for each command pinned in `workspace`, in pin
    order, the first of the `listed` search entries (the workspace's, Fission 180's menu
    entries first) that runs it. A pinned command the workspace does not list is left out."""
    out = []
    for command in pinned(store, workspace):
        for entry in listed:
            if entry.get("name") == command:
                out.append(entry)
                break
    return out


def load():
    try:
        import FreeCAD as App

        text = App.ParamGet(PARAMS).GetString(KEY, "")
        data = json.loads(text) if text else {}
        return {str(k): [str(x) for x in v] for k, v in data.items() if isinstance(v, list)}
    except Exception:
        return {}


def save(store):
    import FreeCAD as App

    App.ParamGet(PARAMS).SetString(KEY, json.dumps(store or {}, sort_keys=True))
