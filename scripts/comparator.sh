#!/usr/bin/env bash
# Comparator: each theorem in lean/JSG/Proofs/ must prove exactly its frozen
# statement in JSG.Statements, using only propext, Quot.sound and Classical.choice,
# and every frozen theorem must have a proof there.
# A self-test runs first: its correct solution must pass, and its mutant (a weaker
# statement under the frozen name) must be rejected for that reason.
# Needs comparator, lean4export and landrun on PATH (scripts/build-comparator-tools.sh).
# Linux only.
set -euo pipefail

# Frozen theorems that a new statements tag adds before their proofs land, one name each, such
# as JSG.some_theorem. Only a change to this file, which only Marley merges, can name one, and
# each must be frozen and still without a proof, so a stale name fails too. Empty: every frozen
# theorem is proved.
awaiting_proof=()

root="$(cd "$(dirname "$0")/.." && pwd)"
lean_dir="$root/lean"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

step() { printf '\n== %s\n' "$1"; }

# targets <root module> <module prefix>: theorems declared in modules under the prefix. Each list
# goes to a file, so that a failure stops the script; read through `< <(...)`, it would leave an
# empty list and no error.
targets() { (cd "$lean_dir" && lake env lean --run ComparatorTargets.lean "$1" "$2"); }

# write_config <file> <challenge> <solution> <theorem>...
# definition_names stays empty, so every definition a statement uses is compared in full.
write_config() {
  python3 - "$@" <<'PY'
import json, sys
path, challenge, solution, *names = sys.argv[1:]
with open(path, "w") as f:
    json.dump({"challenge_module": challenge, "solution_module": solution,
               "theorem_names": names, "definition_names": [],
               "permitted_axioms": ["propext", "Quot.sound", "Classical.choice"]}, f, indent=2)
PY
}

run_comparator() { (cd "$lean_dir" && lake env comparator "$1"); }

in_list() { local x="$1" y; shift; for y in "$@"; do [ "$x" = "$y" ] && return 0; done; return 1; }

# coverage <frozen file> <proved file>: lists the frozen theorems without a proof. Fails if one of
# them isn't in awaiting_proof, or if a name in awaiting_proof is proved or isn't frozen.
coverage() {
  local t bad=0 missing=()
  while IFS= read -r t; do
    grep -qxF -- "$t" "$2" || missing+=("$t")
  done < "$1"
  if [ "${#missing[@]}" -eq 0 ]; then echo "none"; else printf '  %s\n' "${missing[@]}"; fi
  for t in ${missing[@]+"${missing[@]}"}; do
    in_list "$t" ${awaiting_proof[@]+"${awaiting_proof[@]}"} ||
      { echo "FAIL: $t is frozen and has no proof in lean/JSG/Proofs/"; bad=1; }
  done
  for t in ${awaiting_proof[@]+"${awaiting_proof[@]}"}; do
    in_list "$t" ${missing[@]+"${missing[@]}"} ||
      { echo "FAIL: $t is listed as awaiting proof, but it's proved or not frozen"; bad=1; }
  done
  return "$bad"
}

step "Self-test: the correct solution must pass"
targets JSG.Tests.Comparator.Solution JSG.Tests.Comparator.Solution > "$work/self.txt"
mapfile -t self < "$work/self.txt"
if [ "${#self[@]}" -eq 0 ]; then echo "FAIL: the self-test solution has no theorems"; exit 1; fi
write_config "$work/self.json" JSG.Tests.Comparator.Challenge JSG.Tests.Comparator.Solution "${self[@]}"
run_comparator "$work/self.json"

step "Self-test: the mutant must be rejected"
write_config "$work/mutant.json" JSG.Tests.Comparator.Challenge JSG.Tests.Comparator.Mutant "${self[@]}"
if out="$(run_comparator "$work/mutant.json" 2>&1)"; then
  printf '%s\n' "$out"
  echo "FAIL: Comparator accepted the mutant"
  exit 1
fi
if ! printf '%s\n' "$out" | grep -q 'theorem statement do not match'; then
  printf '%s\n' "$out"
  echo "FAIL: the mutant was rejected, but not for its statement"
  exit 1
fi
echo "ok: rejected because its statement differs from the challenge"

step "Proofs against the frozen statements"
targets JSG.Solution JSG.Proofs > "$work/proved.txt"
mapfile -t proved < "$work/proved.txt"
if [ "${#proved[@]}" -eq 0 ]; then
  echo "skipped: no theorems in lean/JSG/Proofs/"
else
  write_config "$work/jsg.json" JSG.Statements JSG.Solution "${proved[@]}"
  run_comparator "$work/jsg.json"
fi

step "Frozen theorems not yet proved, and that check has teeth"
targets JSG.Statements JSG.Statements > "$work/frozen.txt"
[ -s "$work/frozen.txt" ] || { echo "FAIL: JSG.Statements declares no theorems"; exit 1; }
echo "$(wc -l < "$work/frozen.txt") frozen theorems, ${#proved[@]} proved in lean/JSG/Proofs/"
coverage "$work/frozen.txt" "$work/proved.txt" || exit 1
if [ "${#proved[@]}" -gt 0 ]; then
  sed 1d "$work/proved.txt" > "$work/one-less.txt"
  if coverage "$work/frozen.txt" "$work/one-less.txt" > /dev/null; then
    echo "FAIL: the check passed without the proof of ${proved[0]}"
    exit 1
  fi
  echo "ok: without the proof of ${proved[0]}, the check fails"
fi
