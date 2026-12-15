# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog's Enter button, the same whatever order the platform puts the dialog's buttons in.

Qt lays a dialog's buttons out the platform's way: Windows and KDE put Save before Cancel;
Android (the phone, the Quest), macOS and GNOME put Cancel (and Don't Save, Delete) first. Enter
presses the dialog's default push button, and Qt records that default only when setDefault(True)
finds the dialog:

- a button made the default while its button box (or whatever holds it) was not in the dialog
  yet is not recorded, and a second setDefault(True) does nothing (QPushButton::setDefault
  returns when the flag is unchanged);
- a dialog with no default recorded picks one when it shows: its first auto-default button in
  the tab order. That was Cancel in the Save window on Android, macOS and GNOME (Luca on the
  Quest, 2026-12-15: Enter closed it without saving), Browse... in Connect a cloud or NAS on
  every platform, Don't Save when closing a changed older version.

enter_button(button) makes `button` the dialog's Enter button for good. Call it once the button
is inside the dialog (its button box added to the dialog's layout). Scenarios save_enter and
dialog_enter play every platform's order (Fission180Tests/gui/versions_input.use_button_layout).
"""

from . import warn
from .compat import QtWidgets


def enter_button(button):
    """Make `button` its dialog's Enter button (its default). True when done; never raises
    (a failure is logged: Enter then stays whatever Qt picks)."""
    try:
        if not isinstance(button.window(), QtWidgets.QDialog):
            # not in its dialog yet: Qt would not record it (the bug this module is for)
            warn("dialog Enter button: %r is not in its dialog yet" % button.text())
            return False
        button.setDefault(False)
        button.setDefault(True)
        return True
    except Exception as exc:
        warn("dialog Enter button: %s" % exc)
        return False
