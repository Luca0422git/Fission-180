#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Build the renderer the RENDER workspace runs: Cycles' own standalone program.

    python3 tools/fission180/render/build_renderer.py --work FOLDER --out FOLDER [--jobs N]
                                                      [--micromamba PROGRAM] [--step NAME ...]

About 10 minutes on a machine of GitHub's, 3 GB of disk while it runs (FOLDER may go afterwards).

What comes out (OUT/fission180-renderer): the program `cycles` (`cycles.exe`), the libraries it needs
and nothing else, the license text of each of them, and `renderer.json` (versions, every file
with its size, its package and its license). It is a program of its own: Fission 180 starts it with
a scene file and reads the picture it writes, as it does with CalculiX.

How (docs/fission180/dev/briefs/track-f.md):

1. A conda-forge environment with a compiler and the libraries (micromamba, fetched when there is
   none; FreeCAD's own packages come from the same place; Windows: Visual Studio 2022 compiles).
   No FFmpeg, libheif, x264 or x265 in it: conda-forge's OpenImageIO brings those in a GPL build, so
2. OpenImageIO (Apache-2.0) is built here from its source with the few picture formats a
   render needs (PNG, OpenEXR, TIFF, JPEG and the plain ones) and nothing else;
3. Cycles (Apache-2.0) is built here from its source, for the processor only, with one line of
   ours (PATCHES: a scene file's lights also light the shadow catcher) and one file of ours in
   the place of files that say GPL (STAND_INS); a source file that says GPL stops the build;
4. what `cycles` really loads is collected, stripped, and every file's license is checked: a
   GPL, AGPL or unknown license stops the build;
5. the folder renders two scenes alone (no environment of the build around it), and the pictures'
   brightness is what physics says (test_scene.py). Only then it is put into OUT.
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
WINDOWS = os.name == "nt"
FOLDER = "fission180-renderer"
EXE = "cycles.exe" if WINDOWS else "cycles"

SOURCES = {
    # name: (address, tag, commit)
    "cycles": (
        "https://github.com/blender/cycles.git",
        "v5.3.0",
        "b3f6262640f1a2f2d10b55b6ffccbf310ce0f981",
    ),
    "openimageio": (
        "https://github.com/AcademySoftwareFoundation/OpenImageIO.git",
        "v3.2.3.0",
        "3b65ccf4fcc1290e0c7d4088a1999491f2408fa5",
    ),
}
MICROMAMBA = {  # the program that makes the environment, when --micromamba names none
    "win-64": (
        "https://conda.anaconda.org/conda-forge/win-64/micromamba-2.10.0-1.tar.bz2",
        "5f16d17c6f363188752199f35792427e5cd3fb273490858213468969091064c9",
        "Library/bin/micromamba.exe",
    ),
    "linux-64": (
        "https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-1.tar.bz2",
        "ac4e93e4e20c41525042e7c789efc6a3a615a954dfed52afebe83ddafe4199ad",
        "bin/micromamba",
    ),
}
PATCHES = {"cycles": ["cycles-lights-on-shadow-catchers.patch"]}
# our file -> (the file it takes the place of, the folder that goes with it)
STAND_INS = {"cycles": {"atomic_ops.h": ("third_party/atomic/atomic_ops.h", "third_party/atomic/intern")}}
COMPILED = {  # the folders of a source whose code ends up in the program
    "cycles": ("src", "third_party"),
    "openimageio": ("src",),
}
CODE = (".h", ".hh", ".hpp", ".c", ".cc", ".cpp", ".cxx", ".inl")
HEADERS = ("eigen", "fmt", "tsl_robin_map")  # packages that are compiled into the two, no file of their own
PACKAGES = [
    "cxx-compiler",
    "cmake",
    "ninja",
    "python=3.12",
    "numpy",
    "embree=4.5.0",
    "libopencolorio=2.6.0",
    "tbb-devel=2023.2.0",
    "openexr=3.5.5",
    "libtiff",
    "libjpeg-turbo",
    "libpng",
    "pugixml",
    "zstd",
    "zlib",
    "eigen",
    "fmt",
    "tsl_robin_map",
] + (["pefile"] if WINDOWS else ["patchelf"])
# conda-forge's denoiser names OpenImageIO (for its example programs, not for the library), and that
# brings FFmpeg's and libheif's GPL builds: it is installed without what it names
ALONE = ["libopenimagedenoise=2.5.1"]
# OpenImageIO: every optional thing off, so nothing that happens to be there gets in
OIIO_WITHOUT = (
    "FFmpeg Libheif LibRaw DCMTK GIF OpenJPEG OpenVDB Ptex JXL WebP Freetype OpenCV openjph "
    "libuhdr R3DSDK Nuke TBB"
).split()
CYCLES_OFF = (
    "ALEMBIC OPENSUBDIV OPENVDB NANOVDB OSL USD HYDRA_RENDER_DELEGATE DEVICE_CUDA DEVICE_OPTIX "
    "DEVICE_HIP DEVICE_ONEAPI STANDALONE_GUI PATH_GUIDING"
).split()
# libraries every Linux has (glibc); what Windows brings is told by its own folder
LINUX_SYSTEM = re.compile(
    r"^(ld-linux.*|libc|libm|libpthread|libdl|librt|libutil|libresolv)\.so(\.\d+)*$"
)
# where CMake must not look: what a computer happens to have there is not ours to ship
ELSEWHERE = "C:/Strawberry;C:/Strawberry/c;C:/vcpkg" if WINDOWS else "/usr;/usr/local"
RUNTIME = re.compile(r"(vcruntime|msvcp|vcomp|concrt)\d", re.I)  # Microsoft's
# found by name while running, so no import list names them
LOADED_LATER = ("OpenImageDenoise_device_cpu",)

GOOD = (
    "Apache-2.0|MIT|MIT-0|BSD-2-Clause|BSD-3-Clause|Zlib|BSL-1.0|IJG|libtiff|HPND|0BSD|ISC|"
    "PSF-2.0|MPL-2.0|LGPL-2.1-only|LGPL-2.1-or-later|LGPL-3.0-only|LGPL-3.0-or-later|"
    "libpng-2.0|zlib-acknowledgement|bzip2-1.0.6|CC0-1.0|Unlicense|LicenseRef-MicrosoftVisualCpp2015-2022Runtime|"
    "LicenseRef-MicrosoftWindowsSDK10|LicenseRef-Public-Domain|LLVM-exception|GCC-exception-3.1"
).split("|")


RUNTIME_NOTE = """Microsoft Visual C++ Runtime: files Microsoft lets every program that was built with
Visual Studio carry along ("Distributable Code", REDIST list of Visual Studio 2022).
https://visualstudio.microsoft.com/license-terms/
https://learn.microsoft.com/visualstudio/releases/2022/redistribution
"""
OWN_SOURCE = {  # copyleft libraries, shipped unchanged as files of their own: where text and source are
    "libstdcxx": ("GPL-3.0 with the GCC Runtime Library Exception", "gpl-3.0.txt", "https://ftp.gnu.org/gnu/gcc/"),
    "libgcc": ("GPL-3.0 with the GCC Runtime Library Exception", "gpl-3.0.txt", "https://ftp.gnu.org/gnu/gcc/"),
    "libiconv": ("LGPL-2.1", "old-licenses/lgpl-2.1.txt", "https://ftp.gnu.org/gnu/libiconv/"),
}


README = """The renderer of Fission 180's RENDER workspace: the program Cycles %(version)s (Apache-2.0) and the
libraries it needs. Fission 180 starts it by itself; there is nothing to install or to start here.

A build of Fission 180 that has no renderer of its own finds this folder when it is here:

  Windows  %%APPDATA%%\\Fission180\\Fission180\\fission180-renderer
  Linux    ~/.local/share/Fission180/Fission180/fission180-renderer

licenses\\       the license text of every part, and what Fission 180 changed in Cycles
renderer.json   every file with its version, its license and where its source is
"""


def say(text):
    print("[Fission 180] renderer: %s" % text, flush=True)


def stop(text):
    say("STOPPED: %s" % text)
    sys.exit(1)


def again(work, what, tries=4):
    """work(), tried again a minute later when a server did not answer (conda-forge's was down for a
    moment on 2026-12-22, and a build of hours must not end for that)."""
    for number in range(1, tries + 1):
        try:
            return work()
        except (OSError, subprocess.CalledProcessError) as exc:
            if number == tries:
                raise
            say("%s did not work (%s), try %d: again in %d s" % (what, exc, number, 60 * number))
            time.sleep(60 * number)


# -- licenses ---------------------------------------------------------------------------------
def says_gpl(text):
    """True for a source file that puts itself under the GPL (the Lesser one is another license)."""
    if re.search(r"SPDX-License-Identifier:[^\n]*\bA?GPL-", text):
        return "exception" not in text
    return re.search(r"GNU\s+(\W\s+)?(Affero\s+)?General\s+Public\s+License", text) is not None


def license_ok(text):
    """Whether a file under this license (an SPDX expression) may be in the folder: every
    part of an AND is allowed, one part of an OR is. The GCC runtime's GPL carries the
    exception that lets any program ship it."""
    text = (text or "").strip()
    if not text:
        return False
    for depth_free in _split(text, "AND"):
        choices = _split(depth_free, "OR")
        if len(choices) > 1:
            if not any(license_ok(c) for c in choices):
                return False
            continue
        one = depth_free.strip()
        if one.startswith("(") and one.endswith(")"):
            if not license_ok(one[1:-1]):
                return False
            continue
        name, _with, exception = one.partition(" WITH ")
        if exception.strip() == "GCC-exception-3.1" and name.startswith("GPL-3.0"):
            continue
        if name.strip() not in GOOD:
            return False
    return True


def _split(text, word):
    """The parts of an SPDX expression at its outermost `word`."""
    parts, depth, start = [], 0, 0
    for found in re.finditer(r"\(|\)|\b%s\b" % word, text):
        if found.group() == "(":
            depth += 1
        elif found.group() == ")":
            depth -= 1
        elif depth == 0:
            parts.append(text[start : found.start()].strip())
            start = found.end()
    parts.append(text[start:].strip())
    return parts


class Build:
    def __init__(self, options):
        self.work = os.path.abspath(options.work)
        self.out = os.path.abspath(options.out)
        self.jobs = options.jobs
        self.env = os.path.join(self.work, "env")
        self.root = os.path.join(self.work, "root")
        self.oiio = os.path.join(self.work, "oiio-inst")
        self.inst = os.path.join(self.work, "cycles-inst")
        self.folder = os.path.join(self.work, FOLDER)  # (what is checked goes to `out` at the end)
        os.makedirs(self.work, exist_ok=True)
        self.mamba = options.micromamba or self.fetch_micromamba()

    # -- running things ---------------------------------------------------------------------
    def environ(self):
        env = dict(os.environ)
        env.update(MAMBA_ROOT_PREFIX=self.root, CONDA_OVERRIDE_CUDA="0")
        return env

    def run(self, command, log, inside=True, tries=1, **kwargs):
        """Run a program (inside the environment); its output goes to a file, whose end is
        shown when it fails. tries: for one that fetches (a server may not answer)."""
        if inside:
            command = [self.mamba, "run", "-p", self.env] + command
        path = os.path.join(self.work, log + ".log")
        say("%s (%s)" % (" ".join(command[:6]), path))
        def call():
            with open(path, "w", encoding="utf-8", errors="replace") as handle:
                subprocess.check_call(
                    command, stdout=handle, stderr=subprocess.STDOUT, env=self.environ(), **kwargs
                )

        code = 0
        try:
            again(call, log, tries)
        except subprocess.CalledProcessError as exc:
            code = exc.returncode
        if code:
            with open(path, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
            wrong = [n for n, line in enumerate(lines) if re.search(r"error|FAILED", line, re.I)]
            for n in wrong[:12]:
                print("\n".join(line[:300] for line in lines[n : n + 3]))
            print("\n".join(line[:300] for line in lines[-40:]), flush=True)
            stop("%s failed (exit code %d)" % (log, code))

    # -- the steps --------------------------------------------------------------------------
    def fetch_micromamba(self):
        address, digest, name = MICROMAMBA["win-64" if WINDOWS else "linux-64"]
        folder = os.path.join(self.work, "micromamba")
        program = os.path.join(folder, *name.split("/"))
        if not os.path.isfile(program):
            say("fetching %s" % address)
            data = again(lambda: urllib.request.urlopen(address, timeout=300).read(), address)
            if hashlib.sha256(data).hexdigest() != digest:
                stop("%s is not the file it was (its sha256 differs)" % address)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:bz2") as packed:
                inside = packed.extractfile(name)
                os.makedirs(os.path.dirname(program), exist_ok=True)
                with open(program, "wb") as handle:
                    handle.write(inside.read())
            os.chmod(program, 0o755)
        return program

    def step_env(self):
        if os.path.isdir(os.path.join(self.env, "conda-meta")):
            say("the environment is there already")
            return
        self.run(
            [self.mamba, "create", "-y", "-p", self.env, "-c", "conda-forge"]
            + ["--override-channels"]
            + PACKAGES,
            "env",
            inside=False,
            tries=4,
        )
        self.run(
            [self.mamba, "install", "-y", "-p", self.env, "-c", "conda-forge"]
            + ["--override-channels", "--no-deps"]
            + ALONE,
            "env-alone",
            inside=False,
            tries=4,
        )
        bad = [
            name
            for name in os.listdir(os.path.join(self.env, "conda-meta"))
            if re.match(r"(ffmpeg|libheif|x264|x265|libopenimageio)-", name)
        ]
        if bad:
            stop("the environment has %s: the libraries must not bring them" % ", ".join(bad))

    def step_sources(self):
        for name, (address, tag, commit) in SOURCES.items():
            folder = os.path.join(self.work, name)
            if not os.path.isdir(folder):
                say("fetching %s %s" % (name, tag))
                command = (
                    ["git", "-c", "core.autocrlf=false", "clone", "-q", "--depth", "1"]
                    + ["-c", "core.autocrlf=false", "-c", "advice.detachedHead=false", "-b", tag]
                    + [address, folder]
                )
                # (git takes its folder away again when a clone fails)
                quiet = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
                again(lambda: subprocess.check_call(command, env=quiet), "git clone")
            got = subprocess.check_output(["git", "-C", folder, "rev-parse", "HEAD"], text=True)
            if got.strip() != commit:
                stop("%s %s is commit %s, not %s" % (name, tag, got.strip(), commit))
            subprocess.check_call(["git", "-C", folder, "checkout", "-q", "--", "."])
            for patch in PATCHES.get(name, ()):
                say("%s: with %s" % (name, patch))
                with open(os.path.join(HERE, patch), "rb") as handle:
                    text = handle.read().replace(b"\r\n", b"\n")  # (git on Windows writes them)
                subprocess.run(["git", "-C", folder, "apply", "-"], input=text, check=True)
            for ours, (theirs, gone) in STAND_INS.get(name, {}).items():
                say("%s: %s in the place of %s" % (name, ours, theirs))
                shutil.rmtree(os.path.join(folder, *gone.split("/")), ignore_errors=True)
                shutil.copyfile(os.path.join(HERE, ours), os.path.join(folder, *theirs.split("/")))
            self.no_gpl(name)

    def code_files(self, name):
        for part in COMPILED[name]:
            top = os.path.join(self.work, name, *part.split("/"))
            for folder, _folders, names in sorted(os.walk(top)):
                for file in sorted(names):
                    if file.endswith(CODE):
                        path = os.path.join(folder, file)
                        with open(path, encoding="utf-8", errors="replace") as handle:
                            yield os.path.relpath(path, os.path.join(self.work, name)), handle.read()

    def no_gpl(self, name):
        """A source's own license may be fine while one of its files says something else."""
        bad = [path for path, text in self.code_files(name) if says_gpl(text)]
        if bad:
            stop("%s: these files say GPL:\n  %s" % (name, "\n  ".join(bad)))
        say("%s: no source file says GPL" % name)

    def notices(self, name):
        """Whose code is in it under a license that asks for the name in every copy."""
        lines = []
        for path, text in self.code_files(name):
            license_ = re.search(r"SPDX-License-Identifier:\s*(.+?)\s*(\*/)?\s*$", text, re.M)
            if license_ and license_.group(1) != "Apache-2.0":
                lines.append("%s (%s)" % (path.replace("\\", "/"), license_.group(1)))
                lines += ["    " + c for c in re.findall(r"SPDX-FileCopyrightText:\s*(.+?)\s*$", text, re.M)]
        return "\n".join(lines) + "\n"

    def prefix(self):
        return os.path.join(self.env, "Library") if WINDOWS else self.env

    def _cmake(self, source, build, prefix, options, log):
        prefixes = ";".join(p.replace("\\", "/") for p in (self.oiio, self.prefix()))
        self.run(
            ["cmake", "-S", source, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release"]
            + ["-DCMAKE_PREFIX_PATH=" + prefixes, "-DCMAKE_INSTALL_PREFIX=" + prefix]
            + ["-DCMAKE_IGNORE_PREFIX_PATH=" + ELSEWHERE]
            + options,
            log + "-configure",
        )
        self.run(["ninja", "-C", build, "-j", str(self.jobs), "install"], log + "-build")

    def step_oiio(self):
        options = [
            "-DUSE_PYTHON=OFF",
            "-DUSE_QT=OFF",
            "-DUSE_JXL=OFF",
            "-DOIIO_BUILD_TOOLS=OFF",
            "-DOIIO_BUILD_TESTS=OFF",
            "-DBUILD_TESTING=OFF",
            "-DBUILD_DOCS=OFF",
            "-DINSTALL_DOCS=OFF",
            "-DINSTALL_FONTS=OFF",
            "-DUSE_EXTERNAL_PUGIXML=ON",
            "-DOpenImageIO_BUILD_MISSING_DEPS=none",
            "-DSTOP_ON_WARNING=OFF",
            "-DCMAKE_INSTALL_LIBDIR=lib",
        ]
        for name in OIIO_WITHOUT:
            options += ["-DUSE_%s=OFF" % name, "-DENABLE_%s=OFF" % name]
        source = os.path.join(self.work, "openimageio")
        self._cmake(source, os.path.join(self.work, "b-oiio"), self.oiio, options, "oiio")

    def step_cycles(self):
        options = ["-DWITH_LIBS_PRECOMPILED=OFF"]
        options += ["-DWITH_CYCLES_%s=OFF" % name for name in CYCLES_OFF]
        source = os.path.join(self.work, "cycles")
        self._cmake(source, os.path.join(self.work, "b-cycles"), self.inst, options, "cycles")

    # -- collecting ---------------------------------------------------------------------------
    def places(self):
        if WINDOWS:
            return [
                os.path.join(self.oiio, "bin"),
                os.path.join(self.env, "Library", "bin"),
                self.env,
            ]
        return [os.path.join(self.oiio, "lib"), os.path.join(self.env, "lib")]

    def needs(self, path):
        if WINDOWS:
            code = (
                "import pefile,sys;p=pefile.PE(sys.argv[1],fast_load=True);"
                "p.parse_data_directories([1,13]);"
                "print('\\n'.join(e.dll.decode() for n in ('DIRECTORY_ENTRY_IMPORT',"
                "'DIRECTORY_ENTRY_DELAY_IMPORT') for e in getattr(p,n,[])))"
            )
            command = [os.path.join(self.env, "python.exe"), "-I", "-c", code, path]
        else:
            command = [os.path.join(self.env, "bin", "patchelf"), "--print-needed", path]
        return [n for n in subprocess.check_output(command, text=True).split() if n]

    def find(self, name):
        places = self.places()
        if RUNTIME.match(name):  # (Visual Studio puts a copy beside OpenImageIO: not that one)
            places = places[1:]
        for place in places:
            for entry in os.listdir(place):
                if entry.lower() == name.lower() if WINDOWS else entry == name:
                    return os.path.join(place, entry)
        return None

    def system(self, name):
        if not WINDOWS:
            return bool(LINUX_SYSTEM.match(name))
        if RUNTIME.match(name):
            return False  # (Microsoft's runtime: not in every Windows)
        if re.match(r"(api|ext)-ms-", name, re.I) or name.lower() == "ucrtbase.dll":
            return True
        return os.path.isfile(os.path.join(os.environ["SystemRoot"], "System32", name))

    def step_collect(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        libraries = self.folder if WINDOWS else os.path.join(self.folder, "lib")
        os.makedirs(libraries)
        program = os.path.join(self.folder, EXE)
        shutil.copy2(os.path.join(self.inst, EXE), program)
        taken = {EXE: ("cycles", os.path.join(self.inst, EXE))}
        waiting = self.needs(program)
        for name in LOADED_LATER:
            pattern = re.compile(r"^(lib)?%s(\.dll|\.so\.[\d.]+)$" % name)
            found = [
                n for place in self.places() for n in os.listdir(place) if pattern.match(n)
            ]
            if not found:
                stop("%s is not in the environment" % name)
            waiting.append(max(found, key=len))  # (the file itself, not a shorter link to it)
        while waiting:
            name = waiting.pop()
            if name in taken or self.system(name):
                continue
            source = self.find(name)
            if source is None:
                stop("%s is needed and not found" % name)
            real = os.path.realpath(source)
            shutil.copy2(real, os.path.join(libraries, name))
            taken[name] = (self.package_of(real), real)
            waiting += self.needs(real)
        self.strip(taken, libraries)
        self.papers(taken, libraries)

    def strip(self, taken, libraries):
        if WINDOWS:
            return
        strip = [n for n in os.listdir(os.path.join(self.env, "bin")) if n.endswith("-strip")]
        patchelf = os.path.join(self.env, "bin", "patchelf")
        for name in taken:
            path = os.path.join(self.folder if name == EXE else libraries, name)
            os.chmod(path, 0o755)
            here = "$ORIGIN/lib" if name == EXE else "$ORIGIN"
            subprocess.check_call([patchelf, "--force-rpath", "--set-rpath", here, path])
            if strip:
                subprocess.check_call(
                    [os.path.join(self.env, "bin", strip[0]), "--strip-unneeded", path]
                )

    def packages(self):
        if not hasattr(self, "_packages"):
            self._packages = {}
            self._owners = {}
            folder = os.path.join(self.env, "conda-meta")
            for name in sorted(os.listdir(folder)):
                if not name.endswith(".json"):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    data = json.load(handle)
                self._packages[data["name"]] = data
                for path in data.get("files") or []:
                    whole = os.path.join(self.env, path)
                    if not os.path.islink(whole):  # (a link belongs to a -devel package)
                        whole = os.path.realpath(whole)
                        self._owners[os.path.normcase(whole)] = data["name"]
        return self._packages

    def package_of(self, path):
        if os.path.normcase(path).startswith(os.path.normcase(self.oiio)):
            return "openimageio"
        self.packages()
        owner = self._owners.get(os.path.normcase(path))
        if owner is None:
            stop("no package says it made %s" % path)
        return owner

    def papers(self, taken, libraries):
        """Every file's package, version and license; the license texts; renderer.json."""
        about = {
            "cycles": (SOURCES["cycles"][1][1:], "Apache-2.0"),
            "openimageio": (SOURCES["openimageio"][1][1:], "Apache-2.0"),
        }
        for name, data in self.packages().items():
            about.setdefault(name, (data["version"], data.get("license") or ""))
        texts = os.path.join(self.folder, "licenses")
        files, bad = [], []
        for name in sorted(taken, key=str.lower):
            package, _source = taken[name]
            version, license_ = about[package]
            path = os.path.join(self.folder if name == EXE else libraries, name)
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            files.append(
                {
                    "file": os.path.relpath(path, self.folder).replace("\\", "/"),
                    "size": os.path.getsize(path),
                    "sha256": digest,
                    "package": package,
                    "version": version,
                    "license": license_,
                }
            )
            if not license_ok(license_):
                bad.append("%s (%s %s): %s" % (name, package, version, license_ or "none named"))
        compiled = [
            {"package": n, "version": about[n][0], "license": about[n][1]} for n in HEADERS if n in about
        ]
        bad += ["%s: %s" % (c["package"], c["license"]) for c in compiled if not license_ok(c["license"])]
        for package in sorted({f["package"] for f in files + compiled}):
            if not self.license_texts(package, os.path.join(texts, package)):
                bad.append("%s: no license text found" % package)
        if bad:
            stop("these may not be shipped:\n  " + "\n  ".join(bad))
        with open(os.path.join(self.folder, "README.txt"), "w", encoding="utf-8") as handle:
            handle.write(README % {"version": SOURCES["cycles"][1][1:]})
        with open(os.path.join(self.folder, "renderer.json"), "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "program": EXE,
                    "cycles": SOURCES["cycles"][1][1:],
                    "platform": "windows-x64" if WINDOWS else "linux-x64",
                    "sources": {
                        k: {
                            "address": v[0],
                            "commit": v[2],
                            "patches": PATCHES.get(k, []) + list(STAND_INS.get(k, {})),
                        }
                        for k, v in SOURCES.items()
                    },
                    "files": files,
                    "compiled in": compiled,
                },
                handle,
                indent=1,
            )
        total = sum(f["size"] for f in files)
        for f in sorted(files, key=lambda f: -f["size"]):
            say(
                "%8.2f MB  %-44s %-22s %-10s %s"
                % (f["size"] / 1e6, f["file"], f["package"], f["version"], f["license"])
            )
        say("%d files, %.1f MB" % (len(files), total / 1e6))

    def license_texts(self, package, folder):
        """Copy a package's license texts; True when there is at least one."""
        texts, written = {}, {}  # name in the folder -> path; name -> text of ours
        if package in SOURCES:
            source = os.path.join(self.work, package)
            for name in ("LICENSE", "LICENSE.md", "THIRD-PARTY.md", "NOTICE"):
                texts[name] = os.path.join(source, name)
            more = os.path.join(self.inst, "license")
            if package == "cycles" and os.path.isdir(more):
                texts.update((name, os.path.join(more, name)) for name in os.listdir(more))
            for name in PATCHES.get(package, []) + list(STAND_INS.get(package, {})):  # (what we changed)
                texts[name] = os.path.join(HERE, name)
            written["NOTICES.txt"] = self.notices(package)
        else:
            data = self.packages()[package]
            kept = "%s-%s-%s" % (data["name"], data["version"], data["build"])
            for base in (data.get("extracted_package_dir") or "", os.path.join(self.root, "pkgs", kept)):
                place = os.path.join(base, "info", "licenses")
                if base and os.path.isdir(place):
                    for at, _folders, names in os.walk(place):
                        for name in names:  # (the same name in two folders: two texts)
                            path = os.path.join(at, name)
                            texts["-".join(os.path.relpath(path, place).split(os.sep))] = path
                    break
            else:  # (GCC's own libraries carry theirs among their files)
                for path in data.get("files") or []:
                    if re.search(r"(^|/)licenses/", path):
                        texts[os.path.basename(path)] = os.path.join(self.env, path)
            if package in ("vc14_runtime", "vcomp14"):
                written["NOTE.txt"] = RUNTIME_NOTE
            if package in OWN_SOURCE:
                license_, text, source = OWN_SOURCE[package]
                written["SOURCE.txt"] = (
                    "%s %s, unchanged, as conda-forge built it (https://conda-forge.org).\n"
                    "License: %s, https://www.gnu.org/licenses/%s\nSource: %s\n"
                    % (package, data["version"], license_, text, source)
                )
        texts = {name: path for name, path in texts.items() if os.path.isfile(path)}
        if not texts and "NOTE.txt" not in written:
            return False
        os.makedirs(folder, exist_ok=True)
        for name, path in texts.items():
            shutil.copyfile(path, os.path.join(folder, name))
        for name, text in written.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
                handle.write(text)
        return True

    # -- the proof ----------------------------------------------------------------------------
    def step_test(self):
        """A white ball (reflecting 80 %) under an even white light of 1 is 0.8 bright all
        over, whatever the angle. In an environment of its own: nothing of the build's."""
        python = os.path.join(self.env, "python.exe" if WINDOWS else "bin/python")
        code = subprocess.call(
            [self.mamba, "run", "-p", self.env, python, os.path.join(HERE, "test_scene.py")]
            + [self.folder, os.path.join(self.work, "test")],
            env=self.environ(),
        )
        if code:
            stop("the test picture is wrong (exit code %d)" % code)
        whole = os.path.join(self.out, FOLDER)
        shutil.rmtree(whole, ignore_errors=True)
        os.makedirs(self.out, exist_ok=True)
        shutil.copytree(self.folder, whole)
        say("checked, and put into %s" % whole)


STEPS = ("env", "sources", "oiio", "cycles", "collect", "test")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", required=True, help="a folder for the sources and the build")
    parser.add_argument("--out", required=True, help="the folder that gets fission180-renderer")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--micromamba", help="the micromamba program (default: fetched)")
    parser.add_argument("--step", action="append", choices=STEPS, help="only these steps")
    options = parser.parse_args(argv)
    build = Build(options)
    for name in options.step or STEPS:
        say("-- %s" % name)
        getattr(build, "step_" + name)()
    say("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
