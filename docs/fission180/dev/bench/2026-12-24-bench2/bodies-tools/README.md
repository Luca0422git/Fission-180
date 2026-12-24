# The strength check on saved bodies: what this machine ran

`judge.py` is `scratch/bodies/judge.py` of next/gen-c-trial a26841f27fd with one body more, "print3" (`print3-oom.brep.gz` with the study of
`crease-print-solid.FCStd`). Put both into `scratch/bodies` of the checkout to test (if its own `judge.py` changed, add only the two print3 places).

The other body files are in `scratch/bodies` of next/gen-c-trial a26841f27fd: again-cut, again-cut2, again-mill2, again-free2, again-gravity,
again-bracket (.FCStd and again-bracket-body1.brep.gz, 1.2 MB, so not here), crease-print-solid, crease-pair-solid, crease-mill3-shape4,
free4-43g, free5-40g (= "free5"), free5-46g (= "free6"), free6-43g (= "free6b").

Two at a time: `printf '%s\n' cut mill3 bracket pair cut2 | TREE=... FC=... WORK=... xargs -P 2 -n 1 ./one_body.sh`
