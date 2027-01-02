# SPDX-License-Identifier: LGPL-2.1-or-later
"""The program started a second time from a scenario, with a profile of its own: for what shows only after a restart."""

import json
import os
import tempfile

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import harness as h

HERE = os.path.dirname(os.path.abspath(__file__))


def profile():
    """This run's profile folder."""
    return os.environ.get("FREECAD_USER_HOME") or os.path.dirname(App.getUserAppDataDir().rstrip("/"))


def program():
    """The FreeCAD (or Fission 180) program this one is."""
    folders = []
    if os.environ.get("PREFIX"):
        folders.append(os.path.join(os.environ["PREFIX"], "bin"))  # the AppImage's own
    folders.append(os.path.join(App.getHomePath(), "bin"))
    for folder in folders:
        for name in ("Fission180", "fission180", "FreeCAD", "freecad"):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


class Start:
    """One more start: `name` is its result's and log's, `child` the scenario file (in gui/), `env` what to set
    (None: to take away)."""

    def __init__(self, name, child, folder, env):
        self.name = name
        out = os.environ.get("FISSION180_SMOKE_OUT") or tempfile.gettempdir()
        self.result = os.path.join(out, "%s-result.json" % name)
        if os.path.exists(self.result):
            os.remove(self.result)
        there = QtCore.QProcessEnvironment.systemEnvironment()
        own = {
            "FREECAD_USER_HOME": folder,
            "FISSION180_SCENARIO": name,
            "FISSION180_SCENARIO_FILE": os.path.join(HERE, child),
            "FISSION180_SMOKE_OUT": out,
        }
        for key, value in {**own, **env}.items():
            if value is None:
                there.remove(key)
            else:
                there.insert(key, value)
        self.process = QtCore.QProcess()
        self.process.setProcessEnvironment(there)
        self.process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
        self.process.setStandardOutputFile(os.path.join(out, "scenario-%s.log" % name))
        self.process.start(program(), [os.path.join(HERE, "scenario_launcher.py")])

    def finished(self):
        return self.process.state() == QtCore.QProcess.NotRunning

    def report(self, label):
        """Its checks, among this scenario's."""
        try:
            with open(self.result, "r", encoding="utf-8") as handle:
                result = json.load(handle)
        except (OSError, ValueError) as exc:
            h.check("%s: started and gave its result" % label, False, "%s (scenario-%s.log)" % (exc, self.name))
            return
        h.check("%s: started and finished" % label, bool(result.get("finished")))
        for item in result.get("checks", []):
            h.check("%s: %s" % (label, item.get("name")), item.get("ok"), item.get("detail", ""))
