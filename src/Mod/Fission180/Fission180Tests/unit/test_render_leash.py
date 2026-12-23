# SPDX-License-Identifier: LGPL-2.1-or-later
"""Windows ends the renderer with Fission 180 (render.leashed): what is asked of Windows, with a stand-in
for its kernel32 (nothing of it runs here). The numbers are Windows' own, from its documentation:
JOBOBJECT_EXTENDED_LIMIT_INFORMATION is 144 bytes, its LimitFlags are at byte 16, class 9,
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE is 0x2000. The function is read out of render.py, which needs
FreeCAD."""

import ast
import ctypes
import os
import struct
import types
import unittest

RENDER = os.path.join(os.path.dirname(__file__), "..", "..", "fission180", "render.py")


def _leashed():
    with open(RENDER, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "leashed"]
    space = {}
    exec(compile(tree, RENDER, "exec"), space)
    return space["leashed"]


class Kernel:
    def __init__(self, job=77, limited=1, assigned=1):
        self.calls = []

        def call(name, answer):
            def act(*args):
                if name == "SetInformationJobObject":
                    args = args[:2] + (ctypes.string_at(ctypes.addressof(args[2]._obj), args[3]),)
                self.calls.append((name,) + args)
                return answer

            setattr(self, name, act)  # (a function takes restype and argtypes, as ctypes' do)

        call("CreateJobObjectW", job)
        call("SetInformationJobObject", limited)
        call("AssignProcessToJobObject", assigned)
        call("CloseHandle", 1)


class Leash(unittest.TestCase):
    process = types.SimpleNamespace(_handle=1234)

    def test_what_windows_is_asked(self):
        kernel = Kernel()
        let_go = _leashed()(self.process, kernel)
        names = [c[0] for c in kernel.calls]
        self.assertEqual(names, ["CreateJobObjectW", "SetInformationJobObject", "AssignProcessToJobObject"])
        _name, job, kind, data = kernel.calls[1]
        self.assertEqual((job, kind, len(data)), (77, 9, 144))
        self.assertEqual(struct.unpack_from("<I", data, 16)[0], 0x2000)
        self.assertEqual(sum(data), 0x20)  # (nothing else is set)
        self.assertEqual(kernel.calls[2][1:], (77, 1234))
        let_go()
        self.assertEqual(kernel.calls[-1], ("CloseHandle", 77))

    def test_a_refusal_leaves_no_job(self):
        for how, closed in (({"job": None}, False), ({"limited": 0}, True), ({"assigned": 0}, True)):
            kernel = Kernel(**how)
            with self.assertRaises(OSError):
                _leashed()(self.process, kernel)
            self.assertEqual(kernel.calls[-1][0] == "CloseHandle", closed)


if __name__ == "__main__":
    unittest.main()
