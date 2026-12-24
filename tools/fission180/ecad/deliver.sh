#!/usr/bin/env bash
# For the helpers who build the Electronics workspace side by side, each in a worktree of their own:
# joins next/electronics into the branch checked out here, runs the quick electronics tests on the result, and only
# when they pass moves next/electronics on to it (here and on GitHub). One at a time (a lock). Never forces, never
# starts CI: the last commit's text must hold "[skip ci]".
#
#   tools/fission180/ecad/deliver.sh            join, test, deliver
#   tools/fission180/ecad/deliver.sh --take     only join what the others have delivered
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
TRUNK=next/electronics
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "commit first: there are changes"; exit 2; }
exec 9>"$(git rev-parse --git-common-dir)/ecad-deliver.lock"
flock -w 900 9 || { echo "somebody else is delivering for 15 minutes: try again"; exit 3; }
if ! git merge-base --is-ancestor "$TRUNK" HEAD; then
    git merge --no-edit -m "Joined: $TRUNK [skip ci]" "$TRUNK" || {
        echo "CONFLICT: settle it (keep both sides' work), commit with [skip ci], run this again"; exit 4; }
fi
[ "${1:-}" = "--take" ] && { echo "joined, nothing delivered"; exit 0; }
git merge-base --is-ancestor HEAD "$TRUNK" && { echo "nothing to deliver"; exit 0; }
git log -1 --format=%B | grep -qF "[skip ci]" || { echo "the last commit's text has no [skip ci]"; exit 5; }
PY="${FISSION180_PYTHON:-python3}"
# the AI's copy of the guides is made from the guides: a join leaves it out of date
if [ -z "$(git status --porcelain -uno)" ] && ! "$PY" tools/fission180/make_ai_docs.py --check > /dev/null 2>&1; then
    "$PY" tools/fission180/make_ai_docs.py > /dev/null && git add -A src/Mod/Fission180/docs/ai &&
        git commit -q -m "The AI's copy of the guides, made again [skip ci]"
fi
(cd src/Mod/Fission180 && timeout 600 "$PY" -m pytest -q -x -p no:cacheprovider --durations=5 Fission180Tests/unit/test_ecad_*.py \
    Fission180Tests/unit/test_{layout_items_source,neon_panels,ai_wire,every_tool_called,typed_numbers}.py) || {
    echo "NOT delivered: a test fails"; exit 6; }
git push -q . "HEAD:$TRUNK"
for try in 1 2 3 4; do
    git push -q origin "$TRUNK" && { echo "delivered: $(git log -1 --format='%h %s')"; exit 0; }
    sleep $((try * 3))
done
echo "delivered here; GitHub did not answer: the next one brings it"
