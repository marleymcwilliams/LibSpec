#!/usr/bin/env bash
# The repository's checks. Every check that needs no build runs first: the forbidden-token scan,
# the axiom audit's own check, the statements-unchanged check, the CODEOWNERS check, the archive
# check, the pilot's Python tests and its Lean data, links, and word budgets. Then the build, and
# the axiom audit. With --before-build it runs only the first group, so that CI runs them before
# Lake builds anything: a build can run code that changes what the later steps run.
# Runs locally (Git Bash on Windows) and in CI. Exits non-zero on any failure.
set -euo pipefail

before_build=0
case "$*" in
  "") ;;
  --before-build) before_build=1 ;;
  *) echo "usage: bash scripts/check.sh [--before-build]" >&2; exit 2 ;;
esac

root="$(cd "$(dirname "$0")/.." && pwd)"
lean_dir="$root/lean"
fail=0

step() { printf '\n== %s\n' "$1"; }

step "Forbidden tokens in Proofs, Lemmas, Tests, Harness and Pilot, and Gate.lean, and that check has teeth"
dirs=()
for d in Proofs Lemmas Tests Harness Pilot; do
  if [ -d "$lean_dir/JSG/$d" ]; then dirs+=("$lean_dir/JSG/$d"); fi
done
# The harness's entry point sits beside the checks in lean/, outside those directories.
if [ -f "$lean_dir/Gate.lean" ]; then dirs+=("$lean_dir/Gate.lean"); fi
# An axiom may follow attributes and modifiers. implemented_by, extern and unsafe would let the
# harness's compiled code differ from the definitions its theorems are about. The scan can't see
# every syntax, so lean/AxiomAudit.lean also fails on any axiom a swept module declares.
pattern='\bsorry\b|\badmit\b|native_decide|decide[[:space:]]+\+native|\bimplemented_by\b|\bextern\b|\bunsafe\b'
pattern+='|^[[:space:]]*(@\[[^]]*\][[:space:]]*)*((private|protected|noncomputable|partial)[[:space:]]+)*axiom[[:space:]]'
if grep -rnE --include='*.lean' "$pattern" "${dirs[@]}"; then
  echo "FAIL: forbidden token found"
  fail=1
else
  echo "ok"
fi
caught=0
for line in 'axiom a : False' '  private axiom a : False' '@[simp] axiom a : False' \
    '@[instance] protected noncomputable axiom a : False' 'unsafe def f : Nat := 0' \
    '@[implemented_by g] def f : Nat := 0' '@[extern "f"] opaque f : Nat' \
    'theorem t : True := sorry' 'example : 1 = 1 := by native_decide' \
    'example : 1 = 1 := by decide  +native'; do
  if printf '%s\n' "$line" | grep -qE "$pattern"; then caught=$((caught + 1)); else echo "FAIL: the scan misses: $line"; fi
done
for line in 'theorem t : True := trivial' '-- it permits an axiom beyond the three' 'def axiomatic : Nat := 1'; do
  if printf '%s\n' "$line" | grep -qE "$pattern"; then echo "FAIL: the scan flags a clean line: $line"; caught=-99; fi
done
if [ "$caught" -eq 10 ]; then echo "ok: the scan catches each of 10 forbidden lines and passes 3 clean ones"; else fail=1; fi

# audit_ok <output> <by-name lines>: fails on an axiom other than the three, and unless the output
# has one axiom line for each declaration the sweep counted, plus the by-name #print axioms lines,
# so that output with no such lines can't pass.
audit_ok() {
  local joined bad counts n want
  # Join wrapped lines, then pull out every axiom named in a "depends on axioms: [...]" list.
  joined="$(printf '%s\n' "$1" | tr '\n' ' ')"
  bad="$(printf '%s\n' "$joined" \
    | grep -oE 'depends on axioms: \[[^]]*\]' \
    | sed -E 's/.*\[(.*)\]/\1/' | tr ',' '\n' | sed -E 's/^ +| +$//g' \
    | grep -vxE 'propext|Classical\.choice|Quot\.sound' | sort -u || true)"
  if [ -n "$bad" ]; then
    echo "FAIL: disallowed axioms:"
    printf '  %s\n' $bad
    return 1
  fi
  counts="$(printf '%s\n' "$joined" \
    | sed -nE 's/.*axiom audit: ([0-9]+) theorems and ([0-9]+) definitions in [0-9]+ modules.*/\1 \2/p')"
  if [ -z "$counts" ]; then
    echo "FAIL: the audit didn't say how many declarations it audited"
    return 1
  fi
  want=$((${counts% *} + ${counts#* } + $2))
  n="$(printf '%s\n' "$joined" | grep -oE 'depends on axioms: \[|does not depend on any axioms' | grep -c . || true)"
  if [ "$n" -ne "$want" ]; then
    echo "FAIL: the audit printed $n axiom lines, for $want declarations"
    return 1
  fi
  echo "ok: $n declarations, each depending on no axiom beyond propext, Classical.choice and Quot.sound"
}

step "The axiom audit's check of its output (audit_ok) has teeth; the audit runs after the build"
sample="'JSG.a' depends on axioms: [propext]
'JSG.b' does not depend on any axioms
axiom audit: 1 theorems and 0 definitions in 1 modules"
if audit_ok "$sample" 1 > /dev/null &&
  ! audit_ok "" 0 > /dev/null &&
  ! audit_ok "$(printf '%s\n' "$sample" | sed 1d)" 1 > /dev/null &&
  ! audit_ok "${sample/\[propext\]/[propext, sorryAx]}" 1 > /dev/null; then
  echo "ok: the audit's check passes a full sample, and fails on no output, a missing line and sorryAx"
else
  echo "FAIL: the audit's check passed a bad sample or failed a good one"
  fail=1
fi

# Every file the statements' meaning depends on: Statements.lean, each project
# module it imports (transitively; a missing one is still listed, so deleting it
# shows up in the diff), the Lean toolchain, the Mathlib pin and the lakefile.
statement_files() {
  local queue=(JSG.Statements) seen=" " mod file imp
  while [ "${#queue[@]}" -gt 0 ]; do
    mod="${queue[0]}"
    queue=("${queue[@]:1}")
    case "$seen" in *" $mod "*) continue ;; esac
    seen="$seen$mod "
    file="lean/${mod//.//}.lean"
    echo "$file"
    [ -f "$root/$file" ] || continue
    while read -r imp; do
      case "$imp" in JSG | JSG.*) queue+=("$imp") ;; esac
    done < <(sed -nE 's/^[[:space:]]*((public|private)[[:space:]]+)?(meta[[:space:]]+)?import[[:space:]]+(all[[:space:]]+)?([^[:space:]]+).*/\5/p' "$root/$file")
  done
  printf '%s\n' lean/lean-toolchain lean/lake-manifest.json lean/lakefile.toml
}

# Diffs the covered files against the latest statements-v* tag. origin is asked too:
# once a tag exists there, a clone that lacks it fails here instead of skipping.
# CI must be able to reach origin.
statements_check() {
  local local_tag remote_tag="" remote_out remote_ok=1
  local_tag="$(git -C "$root" tag -l 'statements-v*' | sort -V | tail -n 1)"
  if remote_out="$(git -C "$root" ls-remote --tags --refs origin 'statements-v*' 2>/dev/null)"; then
    remote_tag="$(printf '%s\n' "$remote_out" | sed -n 's#.*refs/tags/##p' | sort -V | tail -n 1)"
  else
    remote_ok=0
  fi
  if [ "$remote_ok" -eq 1 ] && [ "$remote_tag" != "$local_tag" ]; then
    echo "FAIL: origin's latest statements tag is '${remote_tag:-none}' but this clone's is '${local_tag:-none}'; fetch tags (git fetch --tags) or push the tag"
    return 1
  fi
  if [ -z "$local_tag" ]; then
    if [ "$remote_ok" -eq 0 ] && [ -n "${CI:-}" ]; then
      echo "FAIL: CI couldn't ask origin for statements tags, so it can't tell 'not frozen yet' from 'tags missing'"
      return 1
    fi
    echo "skipped: no statements-v* tag yet; once one exists, a missing tag fails. It will cover:"
    printf '  %s\n' "${covered[@]}"
    if [ "$remote_ok" -eq 0 ]; then echo "  (origin unreachable: checked local tags only)"; fi
    return 0
  fi
  if git -C "$root" diff --exit-code "$local_tag" -- "${covered[@]}"; then
    echo "ok ($local_tag): ${covered[*]}"
  else
    echo "FAIL: files the statements depend on differ from $local_tag"
    return 1
  fi
}

step "Statements unchanged since the latest statements-v* tag"
mapfile -t covered < <(statement_files)
statements_check || fail=1

# GitHub requires Marley's approval to merge a change to any path .github/CODEOWNERS lists, and
# CLAUDE.md's self-merge rule points to the same file, so the statements' files and the file
# itself must stay listed. So must every file in lean/, as CODEOWNERS gives its reason.
step "CODEOWNERS gives Marley the statements' files, every file in lean/, and itself (scripts/codeowners_check.py), and that check has teeth"
"${PYTHON:-python3}" "$root/scripts/codeowners_check.py" "$root/.github/CODEOWNERS" \
  "${covered[@]}" .github/CODEOWNERS || fail=1
# lean/'s files as git sees them, as for guide/'s word budget below.
lean_files=()
while IFS= read -r -d '' f; do lean_files+=("$f"); done \
  < <(git -C "$root" ls-files -z --cached --others --exclude-standard -- lean | LC_ALL=C sort -zu)
if [ "${#lean_files[@]}" -gt 0 ]; then
  "${PYTHON:-python3}" "$root/scripts/codeowners_check.py" "$root/.github/CODEOWNERS" \
    "${lean_files[@]}" || fail=1
else
  echo "FAIL: git listed no files in lean/"
  fail=1
fi
bash "$root/scripts/test-codeowners-check.sh" || fail=1

step "No archive/, and SirusSC's files in fixtures/sirusc/ as at v1.1 (scripts/archive-check.sh), and that check has teeth"
bash "$root/scripts/archive-check.sh" || fail=1
bash "$root/scripts/test-archive-check.sh" || fail=1

# The pilot's Python, on synthetic input and with no network. The reading lists' and the results
# collector's tests also run in the shard workflow's self-test, but that runs only when started by
# hand or on a pull request that changes a path the workflow lists, and never on main.
step "The pilot's Python: the collectors' metamorphic tests (scripts/test_collect.py), the reading lists' and the results collector's rules, and the tree check's"
for t in test_collect.py test_reading_list.py test_shard_results.py test_pilot_tree.py; do
  "${PYTHON:-python3}" -B "$root/scripts/$t" || fail=1
done

# The pilot's Lean data is generated, so a hand edit, or data changed without it, fails here.
# Reading the release again needs the network, so REPRODUCE.md leaves that to a person.
step "The pilot's Lean data is what pilot/to_lean.py writes from pilot/data/"
regen="$(mktemp -d)"
for spec in "Catalogue catalogue.json comparator-results.json" \
    "Sample sample.json comparator-measurements.json"; do
  read -r name data results <<< "$spec"
  if (cd "$root" && "${PYTHON:-python3}" -B pilot/to_lean.py "pilot/data/$data" \
        --comparator "pilot/data/$results" --name "$name") > "$regen/$name.lean" &&
      cmp -s "$regen/$name.lean" "$lean_dir/JSG/Pilot/$name.lean"; then
    echo "ok: lean/JSG/Pilot/$name.lean"
  else
    echo "FAIL: lean/JSG/Pilot/$name.lean isn't what pilot/to_lean.py writes from pilot/data/$data"
    fail=1
  fi
done
rm -rf "$regen"

step "Links, relative ones in the Markdown and permanent ones in every file, outside archive/ (scripts/check-links.py), and that check has teeth"
"${PYTHON:-python3}" "$root/scripts/check-links.py" "$root" || fail=1
bash "$root/scripts/test-check-links.sh" || fail=1

# Word budgets, so the docs an agent reads can't grow back unnoticed. Words are what `wc -w`
# counts in the C locale. STATEMENTS_REVIEW.md is exempt: it stays whole, and the frozen
# statements' section 17 cites it. Raising a budget weakens this check, so it goes in
# guide/QUEUE.md first (CLAUDE.md, "When to ask the human").
words() {
  local f w n=0
  for f in "$@"; do
    w="$(LC_ALL=C wc -w < "$f")" || return 1
    n=$((n + w))
  done
  echo "$n"
}
budget() {  # budget LIMIT NAME FILE...: fails if the files hold more than LIMIT words
  local limit="$1" name="$2" n
  shift 2
  n="$(words "$@")" || { echo "FAIL: couldn't count the words in $name"; return 1; }
  if [ "$n" -le "$limit" ]; then
    echo "ok: $name, $n words of $limit"
  else
    echo "FAIL: $name has $n words, over its budget of $limit: trim it, or queue a raise in guide/QUEUE.md"
    return 1
  fi
}

step "Word budgets for CLAUDE.md, guide/README.md, and guide/ without STATEMENTS_REVIEW.md, and that check has teeth"
# guide/'s files as git sees them: committed, staged, or untracked and not ignored. With -z, git
# doesn't quote a name such as one with an accent, which would hide its file from the count.
guide_docs=()
while IFS= read -r -d '' f; do
  if [ "$f" != guide/STATEMENTS_REVIEW.md ] && [ -f "$root/$f" ]; then guide_docs+=("$root/$f"); fi
done < <(git -C "$root" ls-files -z --cached --others --exclude-standard -- guide | LC_ALL=C sort -zu)
budget 1300 CLAUDE.md "$root/CLAUDE.md" || fail=1
budget 2000 guide/README.md "$root/guide/README.md" || fail=1
if [ "${#guide_docs[@]}" -gt 0 ]; then
  budget 22500 "guide/ without STATEMENTS_REVIEW.md (${#guide_docs[@]} files)" "${guide_docs[@]}" || fail=1
else
  echo "FAIL: git listed no files in guide/"
  fail=1
fi
n="$(LC_ALL=C wc -w < "$root/CLAUDE.md")" || n=0
if budget "$n" CLAUDE.md "$root/CLAUDE.md" > /dev/null &&
  ! budget "$((n - 1))" CLAUDE.md "$root/CLAUDE.md" > /dev/null; then
  echo "ok: a budget of CLAUDE.md's $n words passes it, and one of $((n - 1)) fails it"
else
  echo "FAIL: a word budget doesn't pass at its limit, or doesn't fail one word below it"
  fail=1
fi

if [ "$before_build" -eq 1 ]; then
  echo
  if [ "$fail" -ne 0 ]; then echo "check.sh --before-build: FAILED"; else echo "check.sh --before-build: passed"; fi
  exit "$fail"
fi

step "Build"
(cd "$lean_dir" && lake build)

step "Axiom audit (lean/AxiomAudit.lean)"
by_name="$(grep -c '^#print axioms ' "$lean_dir/AxiomAudit.lean" || true)"
if out="$(cd "$lean_dir" && lake env lean AxiomAudit.lean 2>&1)"; then
  printf '%s\n' "$out"
  audit_ok "$out" "$by_name" || fail=1
else
  printf '%s\n' "$out"
  echo "FAIL: AxiomAudit.lean did not compile"
  fail=1
fi

echo
if [ "$fail" -ne 0 ]; then echo "check.sh: FAILED"; else echo "check.sh: passed"; fi
exit "$fail"
