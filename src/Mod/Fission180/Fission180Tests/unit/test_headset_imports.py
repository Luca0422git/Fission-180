# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every module that Fission 180's code imports is in the app for headsets and phones, or it is known
that it is not and what uses it is left out there (or does without).

fixtures/quest_apk_modules.json: every module in the released APK of 0.1.0-beta.5.0 (its python311.zip,
lib-dynload, site-packages and FreeCAD's modules). When the APK's build gets a new module
(tools/fission180/android/deps/python/build.sh, freecad/build.sh), add it there. An import that fails
here: does a headset reach it? Then it must do without, in words; add it to ELSEWHERE with the reason."""

import ast
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CODE = os.path.join(HERE, "fission180")
# module (its first word) -> why a headset can do without
ELSEWHERE = {
    "Fem": "Simulation is left out", "ObjectsFem": "Simulation is left out", "femmesh": "Simulation is left out",
    "femsolver": "Simulation is left out", "feminout": "Simulation is left out",
    "scipy": "Simulation is left out (Injection Molding, Shape Optimization, Electronics Cooling), and Generative Design",
    "vtk": "only Shape Optimization and Generative Design ask it, and they are left out (see scipy)",
    "matplotlib": "tried, where a study's results are read: Simulation is left out",
    "Path": "Manufacture is left out", "PathScripts": "Manufacture is left out", "ocl": "Manufacture is left out",
    "opencamlib": "Manufacture is left out",
    "PIL": "the simulation report's pictures", "OCC": "tried first, else FreeCAD's Part",
    "PySide2": "the names of an older Qt", "Show": "tried: FreeCAD's own helper",
    "keyring": "tried: a computer's key store", "secretstorage": "Linux' key store",
    "winreg": "Windows only", "winsound": "Windows only", "msvcrt": "Windows only",
    "_f180android": "only there (its native bridge)", "neon_icon_style": "a file of ours, beside the module",
}


# (a line that looks like an import, also in a text: only a file with an unknown one is read properly)
LIKE = re.compile(r"^[ \t]*(?:import|from)[ \t]+([\w., \t]+)", re.M)


def suspicious(text, there):
    for words in LIKE.findall(text):
        for part in words.partition(" import")[0].split(","):
            module = (part.split() or [""])[0]
            if module and not module.startswith((".", "fission180")) and module not in there:
                return True
    return False


def imports(text):
    """[(module, line, at the top of the file)]"""
    tree = ast.parse(text)
    top = {id(node) for node in tree.body}
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(alias.name, node.lineno, id(node) in top) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            out.append((node.module, node.lineno, id(node) in top))
    return out


class TestHeadsetImports(unittest.TestCase):
    def test_every_import_is_in_the_apk_or_known(self):
        with open(os.path.join(HERE, "Fission180Tests", "fixtures", "quest_apk_modules.json"), encoding="utf-8") as handle:
            there = set(json.load(handle))
        wrong, at_start = [], []
        for folder, _dirs, files in os.walk(CODE):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
                for module, line, top in imports(text) if suspicious(text, there) else ():
                    first = module.partition(".")[0]
                    if module in there or first == "fission180":
                        continue
                    place = "%s:%d imports %s" % (os.path.relpath(path, CODE), line, module)
                    if first not in ELSEWHERE:
                        wrong.append(place)
                    elif top:
                        at_start.append(place)
        self.assertEqual(wrong, [], "not in the headset's app")
        self.assertEqual(at_start, [], "not there, and loaded with the file: the whole file fails to load")


if __name__ == "__main__":
    unittest.main()
