# SPDX-License-Identifier: LGPL-2.1-or-later
"""Counts how often FreeCAD for Windows' CalculiX (ccx.exe) crashes, and what changes it.

CalculiX 2.22 on Windows now and then stops with 0xC0000005 on an input it solves the next time.
This solves the same inputs many times with one thing changed at a time, the ways taken in turn
so that a slow or busy machine is the same for all of them, and counts the crashes of each.

tools/fission180/windows_sim.sh --lab DIR OUT runs it:
  1. capture: the hand calculations once as always, every CalculiX input kept (in FreeCAD);
  2. replay:  those inputs solved again and again, started by FreeCAD's Python and at the same
     time by a plain Python (FISSION180_LAB_PARENT names which one).
The way "watched" runs CalculiX under a small debugger of our own, which prints where a crash
was (Windows wrote no dump). It makes a solve about ten times slower.

What it showed: docs/fission180/dev/hunt-reports/simulation.md.
"""

import collections
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

OUT = os.environ.get("FISSION180_LAB_OUT", ".")
INPUTS = os.path.join(OUT, "inputs")
NO_WINDOW = 0x08000000
DEFAULT_ERROR_MODE = 0x04000000


def _error_mode():
    try:
        import ctypes

        return ctypes.windll.kernel32.GetErrorMode()
    except Exception as exc:
        return str(exc)


def _write(name, data):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)


def capture():
    """The hand calculations as they always run, each input CalculiX gets kept (in OUT/inputs)
    with the exit code it ended with."""
    from fission180 import simulation as sim

    os.makedirs(INPUTS, exist_ok=True)
    started = []

    class Spy:
        def __getattr__(self, name):
            return getattr(subprocess, name)

        def Popen(self, command, **options):
            if "ccx" in os.path.basename(command[0]).lower():
                name = "%03d" % len(started)
                shutil.copyfile(
                    os.path.join(options["cwd"], command[-1] + ".inp"),
                    os.path.join(INPUTS, name + ".inp"),
                )
                process = subprocess.Popen(command, **options)
                started.append((name, process))
                return process
            return subprocess.Popen(command, **options)

    sim.subprocess = Spy()
    from Fission180Tests.headless import sim_benchmarks

    try:
        sim_benchmarks.main()
    finally:
        codes = {name: process.returncode for name, process in started}
        _write(
            "capture.json",
            {
                "ccx": sim._binary("ccx"),
                "codes": codes,
                "error_mode": _error_mode(),
                "path": os.environ.get("PATH"),
                "variables": sorted(os.environ),
            },
        )
        print("[Fission 180] lab capture: %s" % dict(collections.Counter(codes.values())))


def ways():
    """name -> (environment, Popen options, change of the input's text): "as is" is how Fission 180
    starts CalculiX, every other way changes one thing."""
    env = dict(os.environ)
    env["OMP_NUM_THREADS"] = "1"

    def but(**more):
        return dict(env, **more)

    folder = os.path.normcase(os.path.dirname(CCX))
    path = os.pathsep.join(
        p
        for p in env.get("PATH", "").split(os.pathsep)
        if p and os.path.normcase(os.path.abspath(p)) != folder
    )
    few = {k: v for k, v in env.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "PATH")}
    few["OMP_NUM_THREADS"] = "1"
    null = {"stdin": subprocess.DEVNULL}
    return {
        "as is": (env, {}, None),
        "stdin closed": (env, null, None),
        "default error mode": (env, {"creationflags": NO_WINDOW | DEFAULT_ERROR_MODE}, None),
        "with a console": (env, {"creationflags": 0}, None),
        "PATH without FreeCAD": (but(PATH=path), {}, None),
        "few variables": (few, {}, None),
        "OPENBLAS_NUM_THREADS=1": (but(OPENBLAS_NUM_THREADS="1"), {}, None),
        "3 threads": (but(OMP_NUM_THREADS="3"), {}, None),
        "LF line ends": (env, {}, lambda data: data.replace(b"\r\n", b"\n")),
        # OpenBLAS (the maths library ccx uses) told which processor to work for
        "OPENBLAS_CORETYPE=Nehalem": (but(OPENBLAS_CORETYPE="Nehalem"), {}, None),
        # under our debugger: what crashed and where
        "watched": (env, {"watch": True}, None),
    }


def solve(data, env, options):
    """(exit code, solved, output) of CalculiX on one input, in a folder of its own as
    Fission 180 does it."""
    work = tempfile.mkdtemp(prefix="fission180_sim_")
    try:
        with open(os.path.join(work, "SimMesh.inp"), "wb") as handle:
            handle.write(data)
        if options.get("watch"):
            code, out, said = watched([CCX, "-i", "SimMesh"], work, env)
            for lines in said:
                print("[Fission 180] lab crash: " + "\n[Fission 180] lab   ".join(lines))
            sizes = {n: os.path.getsize(os.path.join(work, n)) for n in sorted(os.listdir(work))}
            return code, b"Job finished" in out, out, sizes
        given = {"creationflags": NO_WINDOW} if os.name == "nt" else {}
        given.update(options)
        process = subprocess.Popen(
            [CCX, "-i", "SimMesh"],
            cwd=work,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            **given,
        )
        out = process.communicate()[0]
        sizes = {
            ext: os.path.getsize(os.path.join(work, "SimMesh" + ext))
            for ext in (".frd", ".dat", ".sta", ".cvg")
            if os.path.exists(os.path.join(work, "SimMesh" + ext))
        }
        return process.returncode, b"Job finished" in out, out, sizes
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cpu():
    try:
        import winreg

        key = "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
            return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    except Exception as exc:
        return str(exc)


def watched(command, cwd, env):
    """Run `command` under a small debugger of our own (Windows writes no crash dump for a
    program FreeCAD starts): (exit code, output, [text about each access violation: where, the
    registers, the addresses on the stack that lie in a program or DLL])."""
    import ctypes
    import struct
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi")
    for name in ("ReadProcessMemory", "VirtualQueryEx", "OpenThread", "GetThreadContext"):
        getattr(k, name).restype = ctypes.c_void_p if name == "OpenThread" else ctypes.c_size_t
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.GetThreadContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    size_t, ptr = ctypes.c_size_t, ctypes.c_void_p
    k.ReadProcessMemory.argtypes = [ptr, ptr, ptr, size_t, ptr]
    k.VirtualQueryEx.argtypes = [ptr, ptr, ptr, size_t]
    psapi.GetMappedFileNameW.argtypes = [ptr, ptr, wintypes.LPWSTR, wintypes.DWORD]
    said, modules, threads = [], [], set()
    out_path = os.path.join(cwd, "output.txt")
    with open(out_path, "wb") as out:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW | 0x2,  # DEBUG_ONLY_THIS_PROCESS
        )
    handle = int(process._handle)

    def read(address, size):
        data = ctypes.create_string_buffer(size)
        got = size_t(0)
        k.ReadProcessMemory(handle, address, data, size, ctypes.byref(got))
        return data.raw[: got.value]

    def mapped(address):
        """(base, size of the region, state, protection) of the memory at `address`."""
        info = ctypes.create_string_buffer(48)
        if not k.VirtualQueryEx(handle, address, info, 48):
            return None
        base, alloc, _p, _part, size, state, protect, kind = struct.unpack("<QQIIQIII", info.raw[:44])
        return {"base": base, "alloc": alloc, "size": size, "state": state, "protect": protect, "type": kind}

    names = {}

    def where(address):
        m = mapped(address)
        if not m or m["type"] != 0x1000000:  # MEM_IMAGE
            return None
        base = m["alloc"]
        if base not in names:
            text = ctypes.create_unicode_buffer(600)
            psapi.GetMappedFileNameW(handle, base, text, 600)
            names[base] = text.value.split("\\")[-1]
        return "%s+%#x" % (names[base], address - base)

    def report(tid, code, address, info):
        lines = ["%#x at %s" % (code, where(address) or "%#x" % address)]
        if len(info) >= 2:
            m = mapped(info[1])
            lines.append(
                "%s %#x (%s)"
                % ({0: "reading", 1: "writing", 8: "running"}.get(info[0], info[0]), info[1], m)
            )
        thread = k.OpenThread(0x1FFFFF, False, tid)
        raw = ctypes.create_string_buffer(1232 + 16)
        start = (ctypes.addressof(raw) + 15) & ~15
        ctypes.c_uint32.from_address(start + 0x30).value = 0x10000B
        if thread and k.GetThreadContext(thread, start):
            regs = struct.unpack("<17Q", ctypes.string_at(start + 0x78, 136))
            order = "rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15 rip".split()
            lines.append(" ".join("%s=%x" % r for r in zip(order, regs)))
            rsp = regs[4]
            lines.append("the stack's memory: %s" % mapped(rsp))
            data, at_page = read(rsp, 4096 - rsp % 4096), rsp - rsp % 4096
            for _page in range(12):  # (page by page: a read past the stack's end gives nothing)
                at_page += 4096
                data += read(at_page, 4096)
            found = []
            for i in range(0, len(data) - 7, 8):
                value = struct.unpack_from("<Q", data, i)[0]
                if value > 0x10000:
                    at = where(value)
                    if at:
                        found.append("+%x:%s" % (i, at))
            lines.append("stack: " + " ".join(found[:90]))
            code_bytes = read(regs[16] - 24, 40)
            lines.append("code: " + code_bytes.hex())
        lines.append("threads: %d" % len(threads))
        if thread:
            k.CloseHandle(thread)
        return lines

    event = ctypes.create_string_buffer(176 + 16)
    code = None
    while code is None:
        if not k.WaitForDebugEvent(event, 120000):
            process.kill()
            break
        kind, _pid, tid = struct.unpack_from("<III", event.raw, 0)
        go_on = 0x00010002  # DBG_CONTINUE
        threads.add(tid)
        if kind == 1:  # EXCEPTION_DEBUG_EVENT
            exception, _flags, _next, address, count = struct.unpack_from("<IIQQI", event.raw, 16)
            info = struct.unpack_from("<%dQ" % min(count, 15), event.raw, 16 + 32)
            if exception not in (0x80000003, 0x406D1388):
                go_on = 0x80010001  # DBG_EXCEPTION_NOT_HANDLED
                if len(said) < 3:
                    try:
                        said.append(report(tid, exception, address, info))
                    except Exception as exc:
                        said.append(["the crash could not be read: %s" % exc])
        elif kind == 4:
            threads.discard(tid)
        elif kind == 5:  # EXIT_PROCESS_DEBUG_EVENT
            code = struct.unpack_from("<I", event.raw, 16)[0]
        elif kind in (3, 6):  # a program or DLL loaded: its file handle is ours to close
            k.CloseHandle(struct.unpack_from("<Q", event.raw, 16)[0])
        k.ContinueDebugEvent(_pid, tid, go_on)
    process.wait()
    with open(out_path, "rb") as out:
        return process.returncode, out.read(), said


def replay():
    parent = os.environ.get("FISSION180_LAB_PARENT", "python")
    print("[Fission 180] lab processor: %s, error mode %s" % (cpu(), _error_mode()))
    end = time.time() + 60.0 * float(os.environ.get("FISSION180_LAB_MINUTES", "20"))
    inputs = {}
    for path in sorted(glob.glob(os.path.join(INPUTS, "*.inp"))):
        with open(path, "rb") as handle:
            data = handle.read()
        if data not in inputs.values() and len(data) < float(
            os.environ.get("FISSION180_LAB_BIGGEST", "1500000")
        ):  # (the big ones take too long)
            inputs[os.path.basename(path)] = data
    only = [w for w in os.environ.get("FISSION180_LAB_WAYS", "").split(";") if w]
    chosen = {k: v for k, v in ways().items() if not only or k in only}
    count = {name: collections.Counter() for name in chosen}
    crashes, rounds = [], 0
    while time.time() < end:
        rounds += 1
        for which, data in inputs.items():
            for name, (env, options, change) in chosen.items():
                code, ok, out, sizes = solve(change(data) if change else data, env, options)
                count[name]["solved" if code == 0 and ok else "%#x" % (code & 0xFFFFFFFF)] += 1
                if code not in (0, 201) and len(crashes) < 200:
                    said = [x.strip() for x in out.decode("utf-8", "replace").splitlines()]
                    print(
                        "[Fission 180] lab stop: %s, %s, code %#x, files %s, last said: %s"
                        % (name, which, code & 0xFFFFFFFF, sizes, " | ".join([x for x in said if x][-3:]))
                    )
                    crashes.append(
                        [name, which, code, sizes, len(out), out[-200:].decode("utf-8", "replace")]
                    )
            if time.time() > end:
                break
    _write(
        "replay-%s.json" % parent,
        {
            "parent": sys.executable,
            "error_mode": _error_mode(),
            "inputs": len(inputs),
            "rounds": rounds,
            "count": count,
            "crashes": crashes,
        },
    )
    for name, found in count.items():
        print("[Fission 180] lab %s, %s: %s" % (parent, name, dict(found)))
    print("[Fission 180] lab %s crashed on: %s" % (parent, collections.Counter(c[1] for c in crashes)))
    for which in sorted({c[1] for c in crashes}):
        text = inputs[which].decode("utf-8", "replace").upper()
        print(
            "[Fission 180] lab input %s: %d bytes, %d contacts, %d equations"
            % (which, len(text), text.count("*CONTACT PAIR"), text.count("*EQUATION"))
        )


def _ccx():
    if os.environ.get("FISSION180_LAB_CCX"):
        return os.environ["FISSION180_LAB_CCX"]
    try:
        with open(os.path.join(OUT, "capture.json"), encoding="utf-8") as handle:
            return json.load(handle)["ccx"]
    except (OSError, ValueError, KeyError):
        return "ccx"


CCX = _ccx()

if __name__ == "__main__":
    replay()
