#!/usr/bin/env bash
# Proves that Comparator's landrun sandbox is in force (guide/EXECUTABLE_GATE.md §4).
#
# Comparator always passes --best-effort to landrun, and go-landlock's best-effort mode "will
# succeed without error even when Landlock is not available at all". So a sandbox that isn't
# there would fail silently. This runs landrun with the flags Comparator's buildLandrunArgs
# gives a `lake build`, and requires:
# - a write inside PROJECT_DIR/.lake to work;
# - a write outside it, in PROJECT_DIR and in $HOME, to fail;
# - for each FROZEN_DIR, creating a file in it and changing a file in it to fail;
# - with --verdicts, the same in VERDICTS_DIR, where Comparator writes its verdicts
#   (scripts/pilot-shard.sh);
# - LEAN_NUM_THREADS, if it's set, to reach a sandboxed command.
# It exits 1 otherwise. Run it inside the systemd-run wrapper, as Comparator runs.
#
# usage: bash scripts/sandbox-check.sh [--verdicts VERDICTS_DIR] PROJECT_DIR [FROZEN_DIR...]
set -euo pipefail

verdicts=""
if [ "${1:-}" = --verdicts ]; then
  verdicts="$(cd "$2" && pwd)"
  shift 2
fi
project="$(cd "$1" && pwd)"
shift
prefix="$(cd "$project" && lean --print-prefix)"
git_bin="$(command -v git)"
mkdir -p "$project/.lake"
# Comparator's buildLandrunArgs for safeLakeBuild, with its envPass, readablePaths,
# writablePaths and executablePaths.
args=(--best-effort --ro / --rw /dev -ldd -add-exec
      --env PATH --env HOME --env LEAN_ABORT_ON_PANIC --env LEAN_NUM_THREADS
      --ro "$project" --rwx "$project/.lake" --rox "$prefix" --rox "$git_bin")

# writes <file>: whether a sandboxed shell can write to file, by creating it or appending to it.
writes() { landrun "${args[@]}" -- /bin/sh -c 'echo probe >> "$1"' sh "$1" 2> /dev/null; }
fail() { echo "FAIL: $1"; exit 1; }

inside="$project/.lake/.sandbox-probe-$$"
outside="$project/.sandbox-probe-$$"
home="$HOME/.sandbox-probe-$$"
rm -f "$inside" "$outside" "$home"
writes "$inside" || fail "a sandboxed write inside .lake failed, so the probe itself is broken"
rm -f "$inside"
if writes "$outside"; then rm -f "$outside"; fail "a sandboxed write outside .lake worked: Landlock isn't in force"; fi
if writes "$home"; then rm -f "$home"; fail "a sandboxed write into \$HOME worked: Landlock isn't in force"; fi
echo "ok: inside landrun, a write inside .lake works, and writes outside it fail"

if [ -n "${LEAN_NUM_THREADS:-}" ]; then
  landrun "${args[@]}" -- /bin/sh -c '[ "$LEAN_NUM_THREADS" = "$1" ]' sh "$LEAN_NUM_THREADS" ||
    fail "LEAN_NUM_THREADS doesn't reach a sandboxed command"
  echo "ok: inside landrun, LEAN_NUM_THREADS is $LEAN_NUM_THREADS"
fi

# unwritable <dir> <what>: creating a file in dir, and changing its first file, must fail.
unwritable() {
  local new="$1/.sandbox-probe-$$" old
  if writes "$new"; then rm -f "$new"; fail "a sandboxed write created a file in $2: $1"; fi
  old="$(find "$1" -type f | sed -n 1p)"
  if [ -n "$old" ] && writes "$old"; then fail "a sandboxed write changed a file in $2: $1"; fi
}
for d in "$@"; do
  [ -d "$d" ] || fail "no such directory to check: $d"
  unwritable "$d" "a frozen directory"
done
[ "$#" -eq 0 ] || echo "ok: inside landrun, writes into the $# frozen build directories fail"
if [ -n "$verdicts" ]; then
  unwritable "$verdicts" "the verdicts' directory"
  echo "ok: inside landrun, writes into the verdicts' directory fail"
fi
