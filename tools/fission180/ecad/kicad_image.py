"""Fetches KiCad's official container image from Docker Hub and unpacks it into a plain folder.

No Docker is needed: an image is a list of tar files, one laid over the other. Called by
get_kicad.sh:  python3 kicad_image.py <version> <target folder>

KiCad is GPL: it stays a separate program that Fission 180's checks compare with. Nothing of
it is copied into Fission 180 or shipped with it (docs/fission180/third-party.md).
"""

import hashlib
import json
import os
import shutil
import sys
import tarfile
import urllib.error
import urllib.request

REPOSITORY = "kicad/kicad"
REGISTRY = "https://registry-1.docker.io/v2/" + REPOSITORY
TOKEN = (
    "https://auth.docker.io/token?service=registry.docker.io&scope=repository:%s:pull" % REPOSITORY
)
KINDS = ",".join(
    (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The layers are kept elsewhere; the token must not be sent along to that other server."""

    def redirect_request(self, *args):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _open(url, headers):
    try:
        return _OPENER.open(urllib.request.Request(url, headers=headers), timeout=60)
    except urllib.error.HTTPError as error:
        if error.code in (301, 302, 303, 307, 308):
            return urllib.request.urlopen(error.headers["Location"], timeout=60)
        raise


def _json(url, headers, digest=None):
    with _open(url, headers) as answer:
        data = answer.read()
    if digest and "sha256:" + hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("[Fission 180] %s is not what its checksum says" % url)
    return json.loads(data)


def _download(url, headers, digest, path):
    for attempt in range(4):
        try:
            total = hashlib.sha256()
            with _open(url, headers) as answer, open(path, "wb") as out:
                while block := answer.read(1 << 20):
                    out.write(block)
                    total.update(block)
            if "sha256:" + total.hexdigest() == digest:
                return
            problem = "wrong checksum"
        except (OSError, urllib.error.URLError) as error:
            problem = error
        print("[Fission 180] layer %s: %s, again" % (digest[7:19], problem), flush=True)
    raise SystemExit("[Fission 180] the download of KiCad did not work: %s" % problem)


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.unlink(path)


def _allowed(member, target):
    """tarfile's own guard (nothing outside the target, no setuid); devices are left out."""
    if member.ischr() or member.isblk() or member.isfifo():
        return None
    if os.getuid() != 0:
        member.uid = member.gid = None
        member.uname = member.gname = None
    return tarfile.tar_filter(member, target)


def _unpack(layer, target):
    with tarfile.open(layer) as tar:
        for member in tar:
            folder, name = os.path.split(os.path.normpath("/" + member.name).lstrip("/"))
            inside = os.path.realpath(os.path.join(target, folder))
            if os.path.commonpath((inside, os.path.realpath(target))) != os.path.realpath(target):
                raise SystemExit("[Fission 180] %s leads out of the folder" % member.name)
            # "x was deleted in this layer" is a file called .wh.x
            if name == ".wh..wh..opq":
                for old in os.listdir(inside) if os.path.isdir(inside) else ():
                    _remove(os.path.join(inside, old))
                continue
            if name.startswith(".wh."):
                _remove(os.path.join(inside, name[4:]))
                continue
            goal = os.path.join(inside, name)
            if name and os.path.lexists(goal):
                if not (member.isdir() and os.path.isdir(goal)):
                    _remove(goal)
            tar.extract(member, target, filter=_allowed, numeric_owner=True)


def main(version, target):
    with urllib.request.urlopen(TOKEN, timeout=60) as answer:
        token = json.load(answer)["token"]
    headers = {"Authorization": "Bearer " + token, "Accept": KINDS}
    manifest = _json("%s/manifests/%s" % (REGISTRY, version), headers)
    digest = None
    if "manifests" in manifest:
        digest = [
            one["digest"]
            for one in manifest["manifests"]
            if one["platform"].get("architecture") == "amd64"
        ][0]
        manifest = _json("%s/manifests/%s" % (REGISTRY, digest), headers, digest)
    size = sum(layer["size"] for layer in manifest["layers"])
    print("[Fission 180] KiCad %s: %d MB to download" % (version, size // 1000000), flush=True)

    work = target + ".part"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    config = _json(
        "%s/blobs/%s" % (REGISTRY, manifest["config"]["digest"]),
        headers,
        manifest["config"]["digest"],
    )
    packed = work + ".layer"
    try:
        for layer in manifest["layers"]:
            _download("%s/blobs/%s" % (REGISTRY, layer["digest"]), headers, layer["digest"], packed)
            _unpack(packed, work)
    finally:
        _remove(packed)
    with open(os.path.join(work, "fission180-image.json"), "w", encoding="utf-8") as out:
        json.dump(
            {
                "image": "%s:%s" % (REPOSITORY, version),
                "digest": digest,
                "env": config.get("config", {}).get("Env", []),
            },
            out,
            indent=1,
        )
    shutil.rmtree(target, ignore_errors=True)
    os.rename(work, target)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
