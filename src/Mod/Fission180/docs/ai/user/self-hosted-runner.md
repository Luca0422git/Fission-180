<!-- A copy of docs/fission180/self-hosted-runner.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Luca's home server as a build machine (self-hosted runner)

Set up 2026-12-11 (Luca: "Ive got a server at home that would be perfect for this"; done by his
Master Control session, approved by Amadeus). GitHub's free machines have 4 cores and forget
everything between builds; the server compiles with 8 threads and keeps its compile cache.

**The runner:** "grid-server", repository level, labels `self-hosted` + `fission180-build`. A Docker
container on the server (Ryzen 5 3600): Ubuntu 22.04, user uid 2401 without sudo, 8 threads
(`--cpuset-cpus`, so `nproc` says 8), 18 GB RAM, internet only (no LAN, no Tailscale), persistent
`/ccache` (10 GB), `~/.cache` (pixi / rattler packages) and `/runner/_work`. Its image has python3,
python3-numpy, xvfb, xauth, libgl1, libegl1, libgl1-mesa-dri, fonts-dejavu-core, file, zsync;
`APPIMAGE_EXTRACT_AND_RUN=1`, `LANG=C.UTF-8`. The server restarts Sundays 03:30 Pacific: a build
running then fails; the runner comes back by itself.

**The owner's rule (binding):** the `fission180-build` label is used only by jobs started by
`workflow_dispatch` or a `fission180-v*` tag push, never in a `pull_request` or
`pull_request_target` workflow. `fission180-tests.yml` stays on GitHub's runners. The repository is
public: pull requests from outside contributors need Luca's approval before any workflow runs.
Changing this needs a new plan with Luca and the server's sessions.

**What uses it:** the Linux build job of `fission180-build.yml` (compile, package, its own tests), and since
2026-12-31 the night runs of random parts (`fission180-night.yml`, `tools/fission180/night/README.md`; Luca: "I like the
nightime runs ... cap the testing at 3 nights after we release a big update"): started by `workflow_dispatch` only, never
by a schedule, and they stop within about two minutes when a build waits for the server. They keep the unpacked program in
`~/.cache/fission180-night` (about 4 GB). The Windows build and the 9 GUI scenario parts stay on GitHub. Which machine
builds:
- the run's `linux_runner` choice: `home-server`, `github`, or `auto` (the default);
- `auto`: the home server when the repository variable `FISSION180_SELF_HOSTED` is `true`
  (Settings > Secrets and variables > Actions > Variables), else GitHub's. A tag push uses `auto`.
If the server is off, a job sent to it waits (up to a day): start the run again with `github`.

On the home server the workflow first removes the last build's pixi (the home folder persists,
and setup-pixi will not install over it), installs `patchelf` for the runner's user (`pixi global install`;
rattler-build needs it, GitHub's image has it) and skips "Maximize build space" (it deletes system folders with
sudo), GitHub's cache upload / download (the server's /ccache replaces it) and installing the
test packages (they are in the image; `pytest` is not: `tools/fission180/get_pytest.sh` unpacks it into the
checkout for that run, since 2026-12-29).

**Compile cache findings (2026-12-12).** The server's first two builds compiled everything (43 min
each; ccache 0 of 2,571 hits): the conda compiler is installed afresh for every build (copied across
the container's volumes, so its file time changes) and ccache's default `compiler_check = mtime`
then treats it as a new compiler. Fixed with `compiler_check = content` (a local simulation: two
builds with a freshly copied compiler hit 0/2 with mtime, 1/2 with content). `ignore_options` for
conda's `*-prefix-map` flags is kept as a safety net. The `skip_scenarios` choice of the build
workflow runs a build-machine test without the 9 GUI scenario parts (never on a tag build).

**Result (2026-12-12, build run 48922882727 on develop):** with `compiler_check = content` the
second build on the server hit 2,530 of 2,571 compiles (98.4 %): the compile took **6 min**
(GitHub: 119 min; the server's full compile: 43 min). The whole Linux build job: ~32 min
(package 5, upload 3, its own tests 17) against ~2.5 h on GitHub. The 9 GUI scenario parts still
run on GitHub (~50 min, in parallel), so a full build is now about 1.5 h, led by those tests.

