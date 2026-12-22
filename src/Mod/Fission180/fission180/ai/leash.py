# SPDX-License-Identifier: LGPL-2.1-or-later
"""A program that ends when the one that started it does, however that ended, also while it sits
in OpenCASCADE and none of its own Python runs. The operating system does it: on Windows a job
that ends its programs when its last handle closes; on Linux a pipe that nobody writes to, which
sends its reader the ending signal when the other end closes. Elsewhere such a program ends when
its calculation does (it finds its input closed). Pure Python."""

import os
import subprocess
import sys

from .. import os_files

ENVIRONMENT = "FISSION180_AI_LEASH"
_F_SETSIG = 10  # (Linux; Python's fcntl has no name for it before 3.12)


def test_tools():
    """The tools that only pretend, for the tests of calls that hang: FISSION180_TEST_TOOLS
    names their module, one of Fission 180's own tests. Nothing without it."""
    name = os.environ.get("FISSION180_TEST_TOOLS", "")
    if name.startswith("Fission180Tests."):
        import importlib

        importlib.import_module(name).install()


def start(command, env, **options):
    """The program `command`, started on a leash: keep the answer's `leash` as long as it may live."""
    if sys.platform.startswith("linux"):
        read, write = os.pipe()
        try:
            env = dict(env, **{ENVIRONMENT: str(read)})
            process = subprocess.Popen(
                command, env=env, pass_fds=(read,), **options, **os_files.no_window()
            )
        except Exception:
            os.close(write)
            raise
        finally:
            os.close(read)
        process.leash = os.fdopen(write, "wb", buffering=0)
        return process
    process = subprocess.Popen(command, env=env, **options, **os_files.no_window())
    process.leash = _job(process) if os_files.WINDOWS else None
    return process


def take():
    """In the started program: take the leash its starter holds."""
    number = os.environ.pop(ENVIRONMENT, "")
    if not number or not sys.platform.startswith("linux"):
        return
    import fcntl
    import signal

    fd = int(number)
    fcntl.fcntl(fd, fcntl.F_SETOWN, os.getpid())
    fcntl.fcntl(fd, getattr(fcntl, "F_SETSIG", _F_SETSIG), signal.SIGKILL)
    fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) | os.O_ASYNC | os.O_NONBLOCK)
    try:
        if os.read(fd, 1) == b"":  # (the starter was gone before this)
            os._exit(0)
    except BlockingIOError:
        pass


class _Job:
    """The job's handle; Windows ends the programs in it when it closes."""

    def __init__(self, kernel, handle):
        self.kernel, self.handle = kernel, handle

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def _job(process):
    """The process in a job of its own that ends with this program, or None."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("Basic", Basic),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateJobObjectW(None, None)
        if not handle:
            return None
        limits = Extended()
        limits.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        job = _Job(kernel, handle)
        size = ctypes.sizeof(limits)
        # 9: JobObjectExtendedLimitInformation
        if kernel.SetInformationJobObject(
            handle, 9, ctypes.byref(limits), size
        ) and kernel.AssignProcessToJobObject(handle, int(process._handle)):
            return job
        job.close()
    except Exception:
        pass
    return None
