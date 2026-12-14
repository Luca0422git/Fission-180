# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180: the FreeCAD environment side of build_pc_pivy.sh (read it first).

    python pivy_into_env.py pins --env ENV --freecad-recipe RECIPE.yaml > pins.yaml
        The exact builds of Python, Coin, Qt and SoQt installed in ENV (its conda-meta records) and
        the SWIG range of FreeCAD's own recipe, as a rattler-build variant file: pivy is built
        against exactly what it will run with.

    python pivy_into_env.py install --env ENV --package pivy-...tar.bz2
        Replaces the pivy installed in ENV (conda-forge's) with the package, like a conda installer
        would: only after checking that the package is pivy of the same version, was built for the
        exact Python / Coin / Qt / SoQt builds in ENV, holds only files of pivy's folder in
        site-packages (and its test's files in etc/conda/test-files, which are not installed) and
        needs no prefix rewriting, and that every file it unpacks has the sha256
        the package lists. pivy's licence text goes in too, as LICENSE in pivy's folder
        (site-packages/pivy/LICENSE): a conda package keeps it in info/licenses/, which is never
        installed, so the program shipped pivy without it until now (pivy's ISC licence asks for
        its text in every copy). The old files are moved aside first and put back if anything fails, so
        ENV holds either the old pivy or the new one, never a mix. ENV's conda-meta record is
        replaced by the package's (pixi's lock file still names conda-forge's pivy, so a later
        `pixi install` of ENV would put that back: build_pc_pivy.sh runs after the last one).
        The old files stay aside (ENV/.fission180-pivy-old) for:

    python pivy_into_env.py finish --env ENV     forget them (the new pivy stays)
    python pivy_into_env.py undo --env ENV       put conda-forge's pivy back

    python pivy_into_env.py package-list --env ENV --file packages.txt
        The bundle scripts (package/rattler-build/*/create_bundle.sh) write the program's list of
        packages with `pixi list`, which reads pixi's lock file: its pivy line names conda-forge's
        pivy. When ENV has this pivy, that line is changed to name it (build, size, where it comes
        from); with conda-forge's pivy the list is already right and is left alone.

Never raises: prints "[Fission 180] pivy: FAILED: ..." and exits 1.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import time
from pathlib import Path, PurePosixPath

PINNED = ("python", "coin3d", "qt6-main", "soqt6")
# where rattler-build puts the recipe's license_file in the package (never installed by conda)
LICENCE = "info/licenses/LICENSE"


class Refused(Exception):
    pass


def log(msg):
    print(f"[Fission 180] pivy: {msg}", flush=True)


def records(env):
    """name -> conda-meta record (dict) of every package installed in ENV."""
    meta = Path(env) / "conda-meta"
    if not meta.is_dir():
        raise Refused(f"{env} is not a conda environment (no conda-meta)")
    out = {}
    for path in meta.glob("*.json"):
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
        if "name" in rec:
            rec["_meta_file"] = str(path)
            out[rec["name"]] = rec
    return out


def swig_spec(freecad_recipe):
    """The version range of `swig` in FreeCAD's recipe (package/rattler-build/recipe.yaml)."""
    with open(freecad_recipe, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^\s*-\s*swig\s*([<>=!~][^#\s]*)\s*(#.*)?$", line)
            if m:
                return m.group(1)
    raise Refused(f"no `swig` version range in {freecad_recipe}")


def cmd_pins(args):
    recs = records(args.env)
    lines = ["# Fission 180: written by tools/fission180/pivy/pivy_into_env.py pins (do not edit)"]
    for name in PINNED:
        rec = recs.get(name)
        if not rec:
            raise Refused(f"{name} is not installed in {args.env}")
        key = name.replace("-", "_")
        lines += [f"{key}:", f'  - "{rec["version"]} {rec["build"]}"']
    # Linux: OpenGL's headers (recipe: libgl-devel) of the environment's own libglvnd build
    if "libgl" in recs:
        lines += ["libgl_devel:", f'  - "{recs["libgl"]["version"]} {recs["libgl"]["build"]}"']
    lines += ["swig:", f'  - "{swig_spec(args.freecad_recipe)}"']
    print("\n".join(lines))
    return 0


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pivy_folder(rel):
    """True for a path inside site-packages/pivy/ (lib/python3.X/... on Linux, Lib/... on Windows)."""
    parts = PurePosixPath(rel).parts
    if not parts or parts[0] not in ("lib", "Lib") or ".." in parts or "site-packages" not in parts:
        return False
    i = parts.index("site-packages")
    return len(parts) > i + 2 and parts[i + 1] == "pivy"


def pivy_dir(rel):
    """'lib/python3.11/site-packages/pivy/gui/soqt.py' -> 'lib/python3.11/site-packages/pivy'."""
    parts = PurePosixPath(rel).parts
    return str(PurePosixPath(*parts[:parts.index("site-packages") + 2]))


def exact_pin(spec):
    """'coin3d ==4.0.3 hd74d64a_2' -> ('coin3d', '4.0.3', 'hd74d64a_2'), else None."""
    m = re.match(r"^(\S+)\s+==?(\S+)\s+(\S+)$", spec.strip())
    return m.groups() if m else None


def cmd_install(args):
    env = Path(args.env).resolve()
    pkg = Path(args.package).resolve()
    if not pkg.name.endswith(".tar.bz2"):
        raise Refused(f"{pkg.name}: expected a .tar.bz2 package (build_pc_pivy.sh asks rattler-build for one)")
    recs = records(env)
    old = recs.get("pivy")
    if not old:
        raise Refused(f"no pivy installed in {env}")

    with tarfile.open(pkg, "r:bz2") as tar:
        index = json.load(tar.extractfile("info/index.json"))
        paths = json.load(tar.extractfile("info/paths.json"))["paths"]
        members = {m.name: m for m in tar.getmembers()}

        # The package: pivy, same version, made for exactly this environment.
        if index.get("name") != "pivy" or index.get("version") != old["version"]:
            raise Refused(f"{pkg.name} is {index.get('name')} {index.get('version')}, the environment has pivy {old['version']}")
        pins = {}
        for spec in index.get("depends", []):
            pin = exact_pin(spec)
            if pin:
                pins[pin[0]] = pin[1:]
        for name in PINNED:
            have = recs.get(name)
            if name not in pins or not have or pins[name] != (have["version"], have["build"]):
                raise Refused(f"{pkg.name} was built for {name} {pins.get(name)}, the environment has "
                              f"{(have['version'], have['build']) if have else 'none'}")
        # Its files: only pivy's folder in site-packages, nothing to rewrite.
        new_files, test_files = [], []
        for p in paths:
            rel = p["_path"]
            if rel.startswith("etc/conda/test-files/"):
                test_files.append(rel)  # the package test's files (recipe.yaml, tests:): not shipped
                continue
            if not pivy_folder(rel):
                raise Refused(f"{pkg.name} has a file outside site-packages/pivy: {rel}")
            if p.get("prefix_placeholder"):
                raise Refused(f"{pkg.name}: {rel} needs its prefix rewritten (not expected for pivy)")
            if p.get("path_type", "hardlink") not in ("hardlink", "softlink"):
                raise Refused(f"{pkg.name}: {rel} has path_type {p.get('path_type')}")
            if rel not in members:
                raise Refused(f"{pkg.name}: {rel} is listed but not in the archive")
            new_files.append(rel)
        old_files = list(old.get("files", []))
        for rel in old_files:
            if not pivy_folder(rel):
                raise Refused(f"the installed pivy has a file outside site-packages/pivy: {rel}")
        if not any(PurePosixPath(f).name.startswith("_coin") for f in new_files):
            raise Refused(f"{pkg.name} has no _coin extension module")

        def modules(files):
            return {f for f in files if "__pycache__" not in f}
        missing = sorted(modules(old_files) - modules(new_files))
        if missing:
            raise Refused(f"{pkg.name} lacks files conda-forge's pivy has: {missing[:10]}")
        # pivy's licence text (recipe.yaml, license_file), put next to pivy's own files
        if LICENCE not in members:
            raise Refused(f"{pkg.name} has no {LICENCE} (pivy's licence text)")
        licence_rel = pivy_dir(new_files[0]) + "/LICENSE"

        # Unpack into a staging folder in ENV (same disk: the swap below is renames only).
        stage = env / ".fission180-pivy-new"
        backup = env / ".fission180-pivy-old"
        for d in (stage, backup):
            if d.exists():
                shutil.rmtree(d)
        stage.mkdir()
        try:
            for rel in new_files:
                src = tar.extractfile(members[rel])
                if src is None:
                    raise Refused(f"{pkg.name}: {rel} is not a regular file")
                dst = stage / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                with open(dst, "wb") as out:
                    shutil.copyfileobj(src, out)
                if members[rel].mode & 0o111:
                    dst.chmod(0o755)
            if licence_rel not in new_files:
                (stage / licence_rel).parent.mkdir(parents=True, exist_ok=True)
                with open(stage / licence_rel, "wb") as out:
                    shutil.copyfileobj(tar.extractfile(members[LICENCE]), out)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    by_path = {p["_path"]: p for p in paths}
    for rel in new_files:
        want = by_path[rel].get("sha256")
        if want and sha256(stage / rel) != want:
            shutil.rmtree(stage, ignore_errors=True)
            raise Refused(f"{rel}: sha256 differs from the package's paths.json")
    if licence_rel not in new_files:  # listed with pivy's files: `undo` and conda remove it with them
        by_path[licence_rel] = {"_path": licence_rel, "path_type": "hardlink",
                                "sha256": sha256(stage / licence_rel),
                                "size_in_bytes": (stage / licence_rel).stat().st_size}
        new_files.append(licence_rel)

    # Swap: old files aside, new files in; on any error the old ones go back.
    moved_old, placed_new = [], []
    try:
        for rel in old_files:
            src = env / rel
            if src.exists() or src.is_symlink():
                dst = backup / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(src, dst)
                moved_old.append(rel)
        for rel in new_files:
            dst = env / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / rel, dst)
            placed_new.append(rel)
        # conda-meta: the package's record instead of conda-forge's
        record = dict(index)
        record.update({
            "fn": pkg.name,
            "url": pkg.as_uri(),
            "channel": pkg.parent.parent.as_uri(),
            "md5": hashlib.md5(pkg.read_bytes()).hexdigest(),
            "sha256": sha256(pkg),
            "size": pkg.stat().st_size,
            "files": new_files,
            "paths_data": {"paths_version": 1, "paths": [
                {"_path": rel, "path_type": by_path[rel].get("path_type", "hardlink"),
                 "sha256": by_path[rel].get("sha256"), "size_in_bytes": by_path[rel].get("size_in_bytes")}
                for rel in new_files]},
            "requested_spec": old.get("requested_spec", ""),
            "requested_specs": old.get("requested_specs", []),
        })
        old_meta = Path(old["_meta_file"])
        new_meta = old_meta.parent / f"pivy-{index['version']}-{index['build']}.json"
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old_meta, backup / old_meta.name)
        with open(str(new_meta) + ".tmp", "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
        os.replace(str(new_meta) + ".tmp", new_meta)
        if new_meta != old_meta:
            old_meta.unlink()
    except BaseException as exc:
        log(f"swap failed ({exc!r}): putting conda-forge's pivy back")
        for rel in placed_new:
            try:
                (env / rel).unlink()
            except OSError:
                pass
        for rel in moved_old:
            (env / rel).parent.mkdir(parents=True, exist_ok=True)
            os.replace(backup / rel, env / rel)
        meta_backup = backup / Path(old["_meta_file"]).name
        if meta_backup.exists() and not Path(old["_meta_file"]).exists():
            shutil.copy2(meta_backup, old["_meta_file"])
        for leftover in Path(old["_meta_file"]).parent.glob(f"pivy-{index['version']}-{index['build']}.json*"):
            if str(leftover) != old["_meta_file"]:
                leftover.unlink()
        shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(backup, ignore_errors=True)
        raise
    remove_empty_dirs(env, set(old_files) - set(new_files))
    shutil.rmtree(stage, ignore_errors=True)
    # What `undo` needs until `finish` (build_pc_pivy.sh: after check_pivy.py passed or failed)
    with open(backup / UNDO, "w", encoding="utf-8") as f:
        json.dump({"old_files": moved_old, "new_files": new_files, "old_meta": old["_meta_file"],
                   "new_meta": str(new_meta)}, f, indent=1)
    log(f"{env}: conda-forge's pivy {old['version']} {old['build']} ({len(old_files)} files) replaced by"
        f" {index['build']} ({len(new_files)} files, {pkg.name}; its {len(test_files)} test files left out;"
        f" pivy's licence: {licence_rel})")
    return 0


UNDO = "undo.json"


def remove_empty_dirs(env, rels):
    """Folders that files RELS left empty (pivy/gui/__pycache__ ...), up to ENV."""
    for rel in sorted(rels, key=lambda r: -len(PurePosixPath(r).parts)):
        d = (env / rel).parent
        while d != env and d.is_dir() and not any(d.iterdir()):
            d.rmdir()
            d = d.parent


def cmd_finish(args):
    """Forget the old pivy kept aside by `install` (the new one stays)."""
    backup = Path(args.env).resolve() / ".fission180-pivy-old"
    shutil.rmtree(backup, ignore_errors=True)
    return 0


def cmd_undo(args):
    """Put back the pivy `install` replaced (its files and its conda-meta record)."""
    env = Path(args.env).resolve()
    backup = env / ".fission180-pivy-old"
    if not (backup / UNDO).is_file():
        raise Refused(f"nothing to undo in {env}")
    with open(backup / UNDO, encoding="utf-8") as f:
        undo = json.load(f)
    for rel in undo["new_files"]:
        try:
            (env / rel).unlink()
        except FileNotFoundError:
            pass
    remove_empty_dirs(env, set(undo["new_files"]))
    for rel in undo["old_files"]:
        (env / rel).parent.mkdir(parents=True, exist_ok=True)
        os.replace(backup / rel, env / rel)
    old_meta, new_meta = Path(undo["old_meta"]), Path(undo["new_meta"])
    shutil.copy2(backup / old_meta.name, old_meta)
    if new_meta != old_meta and new_meta.exists():
        new_meta.unlink()
    shutil.rmtree(backup, ignore_errors=True)
    log(f"{env}: conda-forge's pivy is back ({len(undo['old_files'])} files, {old_meta.name})")
    return 0


OURS = "_fission180"  # the end of this pivy's build string (recipe.yaml, build: string)
SOURCE = "Fission 180's build (tools/fission180/pivy: conda-forge's recipe + two fixes)"


def size_text(size):
    """Bytes as pixi list writes them: 2.4 MiB, 581.3 KiB."""
    return f"{size / 1048576:.1f} MiB" if size >= 1048576 else f"{size / 1024:.1f} KiB"


def cmd_package_list(args):
    """The pivy line of the bundle's packages.txt (`pixi list`: pixi.lock) names the pivy in ENV."""
    pivy = records(args.env).get("pivy")
    if not pivy or not pivy["build"].endswith(OURS):
        log(f"{args.file}: the environment has conda-forge's pivy, the list is right as it is")
        return 0
    with open(args.file, encoding="utf-8", newline="") as f:  # its line ends kept as they are
        lines = f.read().split("\n")
    # pixi list's columns: Package, Version, Build, Size (two words), Kind, Source; the same
    # columns are kept (a longer build string pushes the rest of its line along)
    found = 0
    for i, line in enumerate(lines):
        m = re.match(r"^(pivy\s+)(\S+\s+)(\S+\s+)(\S+ \S+\s+)(\S+\s+)\S.*?(\r?)$", line)
        if not m:
            continue

        def cell(old, new):
            return new + " " * max(2, len(old) - len(new))
        size = size_text(pivy["size"]) if pivy.get("size") else m.group(4).strip()
        lines[i] = (m.group(1) + cell(m.group(2), pivy["version"]) + cell(m.group(3), pivy["build"])
                    + cell(m.group(4), size) + m.group(5) + SOURCE + m.group(6))
        found += 1
    if found != 1:
        raise Refused(f"{args.file}: {found} pivy lines, expected 1")
    with open(args.file, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))
    log(f"{args.file}: pivy {pivy['version']} {pivy['build']} (the list named conda-forge's)")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pins")
    p.add_argument("--env", required=True)
    p.add_argument("--freecad-recipe", required=True)
    p = sub.add_parser("install")
    p.add_argument("--env", required=True)
    p.add_argument("--package", required=True)
    for name in ("finish", "undo"):
        sub.add_parser(name).add_argument("--env", required=True)
    p = sub.add_parser("package-list")
    p.add_argument("--env", required=True)
    p.add_argument("--file", required=True)
    args = ap.parse_args(argv)
    t0 = time.time()
    try:
        return {"pins": cmd_pins, "install": cmd_install, "finish": cmd_finish, "undo": cmd_undo,
                "package-list": cmd_package_list}[args.cmd](args)
    except Refused as exc:
        log(f"FAILED: {exc}")
        return 1
    except Exception as exc:  # never a traceback without the reason
        log(f"FAILED: {exc!r} (after {time.time() - t0:.1f} s)")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
